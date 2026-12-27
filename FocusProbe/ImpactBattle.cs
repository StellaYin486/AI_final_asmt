using System;
using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ID;
using Terraria.ModLoader;
using Vec = System.Numerics.Vector2;

namespace FocusProbe;

// Commands are opt-in. Solo battle mode has real consequences for hostile NPCs.
// /livetest and the four single-skill replays remain non-destructive previews.
public sealed class BattleCommand : ModCommand
{
    public override CommandType Type => CommandType.Chat;
    public override string Command => "focusbattle";
    public override string Usage => "/focusbattle";
    public override string Description => "单人实战开关 · 开启后可对敌人造成真实伤害";
    public override void Action(CommandCaller caller, string input, string[] args)
    {
        if (Main.netMode!=NetmodeID.SinglePlayer || Main.gameMenu) return;
        var f=ModContent.GetInstance<FocusSystem>();
        f.ToggleBattle();
        Main.NewText(f.BattleActive ? "实战已开启 · G 结印 / V 近远切换" : "已退出实战");
    }
}

public sealed class PerformanceCommand : ModCommand
{
    public override CommandType Type => CommandType.Chat;
    public override string Command => "focusfx";
    public override string Usage => "/focusfx [low|full|voice|city]";
    public override string Description => "切换减震低闪模式或切换台词";
    public override void Action(CommandCaller caller, string input, string[] args)
    {
        if (Main.netMode!=NetmodeID.SinglePlayer || Main.gameMenu) return;
        ModContent.GetInstance<FocusSystem>().Options(args.Length>0 ? args[0] : "");
    }
}

internal enum Beat { RedCast, RedHit, VioletCast, CoreHit, Graze, Pull, Crush, Frost, Death, Fist, Black, Ink }

public sealed partial class FocusSystem
{
    private BattleAudio audio;
    private NPC[] lane;
    private readonly List<HitBeat> beats = new(32);
    private readonly record struct HitBeat(Beat Kind, Vector2 At, Vector2 Axis, float Size, int Born, int Seed);
    private readonly HashSet<int> touched = new();
    private readonly Dictionary<int,int> pulseFrame = new();
    private readonly Dictionary<int,(NPC part,VioletZone zone)> contacts = new();
    private int battleFrame, eventId, releaseFrame=-100, lastShake=-100;
    private Vector2 releasedAim, kickVector, cameraDrift;
    private PracticeSkill releasedSkill;
    private float force;
    private bool lightFx, previousBlue;
    private bool? selectedLight,selectedCity;
    private bool selectedVoice=true;
    internal bool Cinematic => BattleActive && !lightFx;
    public bool BattleActive => audio!=null && LivePracticeEnabled && InWorld;
    public bool ReducedFx => lightFx;
    public int BattleHits {get;private set;}
    public int BattleKills {get;private set;}
    public int RedHits {get;private set;}
    public int HeartHits {get;private set;}
    public int EdgeHits {get;private set;}
    public int TearHits {get;private set;}
    public int PulseHits {get;private set;}
    public int Words => audio?.Words ?? 0;
    public int CastWords => audio?.CastWords ?? 0;
    public int SampleCount => audio?.VoiceCount ?? 0;
    public int SoundsStarted => audio?.Starts ?? 0;
    public int SoundFailures => audio?.Failed ?? 0;
    public int ReleaseAge => battleFrame-releaseFrame;
    public int MotionCount {get; private set;}
    public int BattleClock => battleFrame;
    // Optional in-process cue observer for the camera-free test recorder.
    // No file access, microphone or extra mixer work in normal play.
    public event Action<string,float,float,float> CuePlayed
    {
        add { if(audio!=null)audio.Sample+=value; }
        remove { if(audio!=null)audio.Sample-=value; }
    }
    public int PoseCount {get; private set;}
    public int HeavyAttacks {get;private set;}
    public int ScreenKicks {get;private set;}
    public int ImpactCount => beats.Count;
    internal bool IsLaneDummy(NPC n) => lane!=null && Array.IndexOf(lane,n)>=0 &&
        n.type==NPCID.BlueSlime && n.aiStyle==-1;
    private static bool Hostile(NPC n)=>n!=null && n.active && n.life>0 && !n.friendly && !n.townNPC &&
        n.lifeMax>5 && !n.CountsAsACritter && n.type!=NPCID.TargetDummy &&
        (uint)n.whoAmI<Main.maxNPCs && ReferenceEquals(Main.npc[n.whoAmI],n);
    internal static bool CanHurt(NPC n)=>Hostile(n) && !n.dontTakeDamage && !n.immortal && n.CanBeChasedBy();
    private static int Victim(NPC n)=> (uint)n.realLife<Main.maxNPCs && Main.npc[n.realLife].active ?
        n.realLife:n.whoAmI;
    private static bool HeavyBody(NPC n)=>n.boss || n.realLife>=0 || n.knockBackResist<=0f;
    private static float Gap2(NPC n,Vector2 p)=>Vector2.DistanceSquared(p, Vector2.Clamp(p,n.position,n.position+n.Size));
    internal void Options(string selection)
    {
        if (!BattleActive) return;
        if (selection=="city") {if(lane!=null) {city=!city;selectedCity=city;}return;}
        if (selection=="voice")
        {
            audio.ToggleVoice();selectedVoice=audio.VoiceEnabled;
            Main.NewText(!audio.VoiceEnabled ? "台词关闭" : SampleCount==0 ? "没有找到本地配音" : "台词开启");
            return;
        }
        if (selection is not ("low" or "full" or ""))
        {
            Main.NewText("/focusfx low · full · voice · city");
            return;
        }
        lightFx=selection switch { "low"=>true,"full"=>false,_=>!lightFx };
        selectedLight=lightFx;
        Main.NewText(lightFx ? "轻量演出 · 减少闪光并关闭震屏" : "完整演出");
    }

    internal void ToggleBattle()
    {
        if (!InWorld) return;
        if (BattleActive) { EndPractice(); return; }
        if (PracticeEnabled) EndPractice();
        StartBattle(null);
    }

    private void StartBattle(NPC[] training)
    {
        ResetFocus();
        PracticeEnabled=LivePracticeEnabled=true;
        lane=training;
        audio=new BattleAudio();
        // Both forms may hit world enemies. Only supplied training dummies
        // may be reset, moved back into the lane or respawned by FocusBench.
        ink=new InkRange(Main.npc,null,this);
        melee=new MeleeRange(Main.npc,this);
        lightFx=selectedLight??(Environment.GetEnvironmentVariable("FOCUS_LOW_FX")=="1");
        if(!selectedVoice)audio.ToggleVoice();
        BattleHits=BattleKills=HeartHits=EdgeHits=TearHits=PulseHits=RedHits=0;
        PeakStrike=JoinedPulses=MotionCount=PoseCount=HeavyAttacks=ScreenKicks=0;
        releaseFrame=lastShake=-100;
        battleFrame=eventId=0;
        previousBlue=false;
        SetStage(training!=null);
        if(training!=null && selectedCity.HasValue)city=selectedCity.Value;
        SorcererLayer.Warm();
        ForceVfx.Warm();
    }

    private void EndBattle()
    {
        duel?.Clear(); duel=null;
        audio?.Dispose();
        audio=null;
        city=false;
        lane=null;
        figures.Clear();
        inspected=null;
        recent.Clear();
        maskAtlas?.Dispose();
        maskAtlas=null;
        skyline=null;
        contacts.Clear();
        pulseFrame.Clear();
        touched.Clear();
        beats.Clear();
        force=0;
        cameraDrift=Vector2.Zero;
        ClearInfinity();
    }

    private void Impact(Beat type, Vector2 at, Vector2 dir, float size, float kick=0f)
    {
        if (!BattleActive) return;
        if (beats.Count>=32) beats.RemoveAt(0);
        dir=dir.SafeNormalize(Vector2.UnitX);
        beats.Add(new(type,at,dir,size,battleFrame,++eventId));
        float scale=Math.Clamp((1250f-Vector2.Distance(at,Main.LocalPlayer.Center))*.002f,0,1);
        Shake(dir,kick*scale);
    }

    private void Shake(Vector2 dir,float kick)
    {
        if (lightFx || kick<.2f || kick<force*.6f && battleFrame-lastShake<4) return;
        kickVector=dir.SafeNormalize(Vector2.UnitX);
        force=Math.Min(7.5f,kick);
        lastShake=battleFrame;
        ScreenKicks++;
    }

    // Damped, deterministic two-axis kick. Never modifies UI, game speed,
    // time scale, the player, or the recorded direction of a released spell.
    public override void ModifyScreenPosition()
    {
        cameraDrift=Vector2.Zero;
        int t=battleFrame-lastShake;
        if (!BattleActive || lightFx || Blocked || t<0 || t>=13) return;
        float fade=1-t/13f;
        Vector2 v=(kickVector*MathF.Cos(t*1.48f) +
            new Vector2(-kickVector.Y,kickVector.X)*(.44f*MathF.Sin(t*2.34f))) * (force*fade*fade);
        cameraDrift=new(MathF.Round(v.X),MathF.Round(v.Y));
        Main.screenPosition+=cameraDrift;
    }

    private void OnCast()
    {
        releaseFrame=battleFrame;
        releasedSkill=trial.Skill;
        audio.Cast(releasedSkill);
        var aim=PracticeAim;
        var p=Main.LocalPlayer;
        switch (trial.Skill)
        {
            case PracticeSkill.Red:
                aim=Xna(trial.Flight.Direction);
                Impact(Beat.RedCast,Origin+aim*23f,aim,1f,2.6f);
                audio.Cue("RedShot",Origin,.55f);
                break;
            case PracticeSkill.Purple:
                var purple=trial.Purple;
                aim=Xna(purple.Direction);
                Impact(Beat.VioletCast,Xna(purple.Start),aim,purple.Full?1f:.6f,purple.Full?5f:2.5f);
                audio.Cue("Rift",Origin,purple.Full?.68f:.41f,purple.Full?-.12f:.18f);
                break;
            case PracticeSkill.Blue:
                aim=new Vector2(p.direction,0);
                pulseFrame.Clear();
                Impact(Beat.Pull,Xna(trial.Blue.Center),aim,1,3.2f);
                audio.Cue("Crush",Xna(trial.Blue.Center),.59f);
                break;
            case PracticeSkill.Void:
                aim=new Vector2(p.direction,0);
                Impact(Beat.Frost,p.Bottom,-Vector2.UnitY,1,2.5f);
                audio.Cue("Frost",p.Center,.51f);
                break;
        }
        releasedAim=aim;
    }

    private void BattleTick(int before)
    {
        if (!BattleActive) return;
        battleFrame++;
        for (int i=figures.Count-1;i>=0;i--) if (battleFrame-figures[i].Last>=54) figures.RemoveAt(i);
        audio.Step();
        for (int i=beats.Count-1;i>=0;i--) if (battleFrame-beats[i].Born>=34) beats.RemoveAt(i);
        if (trial.Shots!=before) OnCast();
        else if (trial.Stage==CastStage.Idle) audio.CancelLock();
        bool blue=trial.Blue?.Active==true;
        float pressure=blue?.185f+.054f*Math.Abs(PracticeAxis):0f;
        float current=ChargingPractice && !voidRange?.053f+.122f*trial.Glow(Now):0f;
        if(MeleeMode && melee.Seq.Phase==MeleePhase.Basic && melee.Seq.Step==4)
            current=.046f+.146f*Ease01(melee.Seq.Frame/36f);
        if(MeleeMode && melee.CutAge>=0)
            current=.09f+.26f*Ease01(melee.CutAge/20f);
        if (previousBlue && !blue && !Blocked)audio.Cue("Collapse",trial.Blue==null?Origin:PracticeCenter,.43f,.14f);
        previousBlue=blue;
        audio.Sustain(pressure,blue ? PracticeCenter:Origin,current);
        foreach(var e in trial.Effects)
        {
            if (e.Flight is {Impact: not Contact.None, Progress: 0f} r) Explode(r);
            if (e.Purple!=null) ProcessViolet(e.Purple);
            if (e.Domain?.Ticks==14)
            {
                Impact(Beat.Frost,Xna(e.Domain.Center),Vector2.UnitY,1.45f,6f);
                audio.Cue("Glass",Xna(e.Domain.Center),.32f,-.5f);
            }
            if(e.Domain?.Ticks==DomainField.FreezeTicks)
                audio.Cue("Collapse",Xna(e.Domain.Center),.51f,-.22f);
        }
    }

    internal int Damage(NPC n,int basePower,Vector2 direction,bool critical=false,Tone style=Tone.Ordinary)
    {
        if (!BattleActive || !CanHurt(n)) return 0;
        int id=Victim(n);
        var body=Main.npc[id];
        if (!Hostile(body) || body.immortal) return 0;
        int old=body.life;
        Vector2 vel=n.velocity;
        bool frozen=VoidHeld(n);
        bool mark=UseMask(n);
        inspected=mark?n:null;
        measuredHit=0;
        try
        {
            Main.LocalPlayer.ApplyDamageToNPC(n,basePower,0,direction.X<0?-1:1,critical,DamageClass.Generic,false);
        }
        finally {inspected=null;}
        if (n.active && frozen) n.velocity=vel;
        int loss=Math.Max(0,old-(body.active ? Math.Max(body.life,0) : 0));
        if (loss<=0) return 0;
        if(mark)RecordNumber(n,measuredHit>0?measuredHit:loss,critical?Tone.Heavy:style);
        RegisterDamage(n,loss);
        if(Rival(n))duel.TookDamage(loss,style==Tone.Black);
        BattleHits++;
        if (!body.active || body.life<=0) BattleKills++;
        return loss;
    }

    private void Explode(RedFlight shot)
    {
        Vector2 pos=Xna(shot.Center), aim=Xna(shot.Direction);
        var near=new Rectangle((int)pos.X-RedFlight.HitRadius,(int)pos.Y-RedFlight.HitRadius,
                                2*RedFlight.HitRadius,2*RedFlight.HitRadius);
        Impact(Beat.RedHit,pos,aim,shot.Radius,4.6f+2.6f*shot.Power);
        audio.Cue("RedBreak",pos,.82f,.08f-.25f*shot.Power);
        touched.Clear();
        // A direct target is processed first. Other parts sharing its health
        // cannot also receive blast damage.
        void Hit(NPC n,bool direct)
        {
            int id=Victim(n);
            if (!touched.Add(id)) return;
            Vector2 v=direct ? aim : (n.Center-pos).SafeNormalize(aim);
            bool held=VoidHeld(n);
            if (Damage(n,direct?StrikeRules.RedDirect:StrikeRules.RedBlast,v,style:Tone.Red)<=0)return;
            RedHits++;
            if (!n.active || HeavyBody(n) || held) return;
            float speed=(direct?1f:.76f)*(7f+12f*shot.Power)*Math.Clamp(n.knockBackResist,.12f,1f);
            n.velocity=v*speed;
            if (IsLaneDummy(n)) ImpelDummy(n,v*speed);
        }
        if (shot.Impact==Contact.Enemy)
            foreach (var n in Main.ActiveNPCs)
                if (CanHurt(n) && near.Intersects(n.Hitbox)) { Hit(n,true); break; }
        foreach (var n in Main.ActiveNPCs)
        {
            if (!CanHurt(n) || touched.Contains(Victim(n)) || Gap2(n,pos)>shot.Radius*shot.Radius) continue;
            if (!Collision.CanHitLine(pos-aim*3,1,1,n.position,n.width,n.height)) continue;
            Hit(n,false);
        }
    }

    private void ProcessViolet(PurpleFlight p)
    {
        contacts.Clear();
        foreach(var n in Main.ActiveNPCs)
        {
            if (!CanHurt(n)) continue;
            var zone=p.Strikes.Zone(p,new Vec(n.Center.X,n.Center.Y),new Vec(n.width*.5f,n.height*.5f));
            if (zone==VioletZone.Miss)continue;
            int id=Victim(n);
            if (!contacts.TryGetValue(id,out var best) || (int)best.zone<(int)zone) contacts[id]=(n,zone);
        }
        bool sounded=false;
        foreach (var pair in contacts)
        {
            var (n,zone)=pair.Value;
            if (!p.Strikes.Claim(pair.Key,p.Ticks,zone))continue;
            Vector2 pos=Vector2.Clamp(Xna(p.Center),n.position,n.position+n.Size);
            Vector2 aim=Xna(p.Direction);
            if (Damage(n,StrikeRules.Damage(zone,p.Strength),aim,style:zone==VioletZone.Heart?Tone.Heart:Tone.Violet)<=0)continue;
            p.RecordStrike();
            if (zone==VioletZone.Heart)
            {
                HeartHits++;
                Impact(Beat.CoreHit,n.Center,aim,1,7.5f);
                if (!sounded) audio.Cue("Black",pos,.74f,-.27f);
                sounded=true;
            }
            else
            {
                bool fissure=zone==VioletZone.Rift;
                if(fissure) TearHits++; else EdgeHits++;
                Impact(Beat.Graze,pos,aim,fissure?.36f:.76f,fissure?0:1.9f);
                if (!fissure) audio.Cue("Glass",pos,.31f,-.13f);
            }
        }
    }

    private void PulseBlue(BlueControl ball)
    {
        if (!BattleActive || !ball.Active || ball.Ticks%StrikeRules.BlueInterval!=0) return;
        var at=Xna(ball.Center);
        touched.Clear();
        foreach (var n in Main.ActiveNPCs)
        {
            if (!CanHurt(n) || Gap2(n,at)>StrikeRules.BlueBody*StrikeRules.BlueBody ||
                !Collision.CanHitLine(at,1,1,n.position,n.width,n.height) || !touched.Add(Victim(n))) continue;
            Vector2 pos=n.Center;
            bool deep=Gap2(n,at)<100f;
            if (Damage(n,deep?StrikeRules.BluePulse:StrikeRules.BlueBrush,at-pos,style:Tone.Blue)<=0) continue;
            PulseHits++;
            pulseFrame[n.whoAmI]=battleFrame;
            bool dead=!n.active || n.life<=0;
            Impact(dead ? Beat.Death:Beat.Crush, pos, (pos-at).SafeNormalize(Vector2.UnitY),deep?1f:.55f,dead?2.8f:.65f);
            audio.Cue(dead?"Glass":"Surge",pos,dead?.51f:.168f,dead?0f:-.2f+((battleFrame/12)%4)*.089f);
        }
    }

    internal void BasicBeat(Vector2 pos,Vector2 dir,int kind,bool heavy)
    {
        if (!BattleActive) return;
        if (kind==0)
        {
            if (heavy) HeavyAttacks++;
            audio.Cue("Ink",pos,heavy?.4f:.24f,heavy?-.22f:.1f);
            return;
        }
        bool black=kind>=5;
        if (kind<0)
        {
            Impact(Beat.Ink,pos,dir,heavy?1f:.38f,heavy?3f:.85f);
            audio.Cue(heavy?"Heavy":"Pulse",pos,heavy?.49f:.24f,.18f);
            return;
        }
        Impact(black?Beat.Black:Beat.Fist,pos,dir,black ? (kind==8 ? 1.4f:1) : heavy?.85f:.38f,
            black ? (kind==8 ? 7f:5f) : heavy ? 3.2f:1.65f);
        float pitch=kind switch{2=>.16f,3=>.13f,4=>-.18f,5=>.07f,6=>-.067f,7=>-.155f,8=>-.074f,_=>0};
        audio.Cue(kind==8?"Final":black?"Black":heavy?"Heavy":"Pulse",pos,
            kind==8?.94f:black?.74f:heavy?.58f:.4f,pitch);
    }
}
