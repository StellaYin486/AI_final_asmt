using System;
using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using ReLogic.Content;
using Terraria;
using Terraria.ID;
using Terraria.DataStructures;
using Terraria.Localization;
using Terraria.ModLoader;

namespace FocusProbe;

// Content belongs to RoofDuel. Only the separate single-player FocusLab
// harness can supply the three temporary targets required to start this fight.
public sealed partial class FocusSystem
{
    private RooftopDuel duel;
    public bool DuelActive=>BattleActive && duel!=null;
    public bool DuelEnded=>DuelActive && duel.Rules.Ended;
    public bool DuelHigh=>DuelActive && duel.High;
    public string DuelStage=>duel?.Rules.Beat.ToString()??"Off";
    public int DuelAge=>duel?.Rules.Age??0;
    public int DuelTime=>duel?.Rules.Clock??0;
    public int DuelShots=>duel?.Shots??0;
    public int DuelWounds=>duel?.Wounds??0;
    public int DuelDodges=>duel?.Dodges??0;
    public int DuelBreaks=>duel?.Breaks??0;
    public int DuelSnuffed=>duel?.Snuffed??0;
    public int DuelFrozen=>duel?.Frozen??0;
    public int DuelLock=>duel?.Rules.Countdown??0;
    public float DuelMark=>duel?.Rules.TargetX??0;
    public NPC DuelEnemy=>duel?.Boss;
    public Projectile DuelArrow=>duel?.Arrow;
    private bool Rival(NPC n)=>duel!=null && duel.Owns(n);
    private bool Breakthrough(Projectile p)=>duel!=null && duel.Arrow==p;
    public bool StartRoofDuel(bool high)
    {
        if(!BattleActive || lane==null || duel!=null || Main.worldName!="FocusLab" ||
            !ModLoader.HasMod("FocusBench") || Main.dedServ || Main.netMode!=NetmodeID.SinglePlayer ||
            !ModContent.TryFind<ModNPC>("RoofDuel/Sukuna",out var boss) ||
            !ModContent.TryFind<ModProjectile>("RoofDuel/FlyingCut",out var blade))return false;
        NPC actor=NPC.NewNPCDirect(new EntitySource_Misc("FocusProbe.Rooftop"),
            (int)roof.X+273,(int)roof.Y,boss.Type);
        if(actor==null || !actor.active || actor.whoAmI>=Main.maxNPCs || actor.type!=boss.Type)return false;
        try
        {
            duel=new RooftopDuel(this,actor,blade.Type,high);
        }
        catch
        {
            actor.active=false;
            throw;
        }
        foreach(var n in lane) if (IsLaneDummy(n) && n.active && n.damage==0 &&
            !n.friendly && n.noGravity && Main.npc[n.whoAmI]==n) n.active=false;
        Main.LocalPlayer.statLife=Main.LocalPlayer.statLifeMax2;
        return true;
    }

    internal bool SparePlayer(Player p)
    {
        if (p.whoAmI!=Main.myPlayer || !DuelActive || !duel.Striking)return false;
        p.statLife=1;
        duel.Knockout=true;
        return true;
    }

    private sealed partial class RooftopDuel
    {
        private readonly FocusSystem game;
        private readonly int kind;
        private readonly ModNPC identity;
        internal readonly NPC Boss;
        internal readonly bool High;
        internal readonly DuelRules Rules=new();
        internal int Shots, Wounds, Dodges, Breaks, Snuffed, Frozen;
        internal bool Striking,Knockout;
        internal bool HoldArrow {get;private set;}
        private bool Held, extinguished, flameHit;
        internal bool Reeling {get;private set;}
        private int side=-1, lastHit=-200, initialHealth,trailLife,trailTick,landed=-200;
        private Vector2 position, startPoint,destination,fireSource,attack,ending;
        private readonly Texture2D act,portrait,temple,script,arrival;
        private readonly List<Blade> blades=new(36);
        private readonly Vector2[] motion=new Vector2[10];
        private Blade arrow;
        private int thaw, injured=-100;
        private Vector2 injuredAt;
        private int age=>Rules.Age;
        private DuelBeat beat=>Rules.Beat;
        private int time=>Rules.Clock;
        private bool light=>game.ReducedFx;
        private static Player player=>Main.LocalPlayer;
        private BattleAudio sound=>game.audio;
        private Vector2 target=>new(Rules.TargetX,Rules.TargetY);
        private Vector2 ground=>game.roof;
        private sealed class Blade
        {
            internal Projectile P;
            internal ModProjectile Part;
            internal int Id;
            internal bool Active=>P.active && P.identity==Id && ReferenceEquals(P.ModProjectile,Part) &&
                P.whoAmI<Main.maxProjectiles && ReferenceEquals(Main.projectile[P.whoAmI],P);
        }
        internal Projectile Arrow=>arrow?.Active==true?arrow.P:null;
        internal bool Owns(NPC n)=>ReferenceEquals(n,Boss) && n!=null && ReferenceEquals(n.ModNPC,identity)
            && (uint)n.whoAmI<Main.maxNPCs && ReferenceEquals(Main.npc[n.whoAmI],n);
        internal RooftopDuel(FocusSystem f,NPC actor,int bladeType,bool high)
        {
            game=f;
            High=high;
            Boss=actor;identity=actor.ModNPC;
            kind=bladeType;
            Texture2D Load(string key)=>ModContent.Request<Texture2D>("FocusProbe/Assets/Actor/"+key,
                AssetRequestMode.ImmediateLoad).Value;
            act=Load("Rival");arrival=Load("Arrival");portrait=Load("Pact");temple=Load("Refuge");script=Load("Script");
            actor.life=actor.lifeMax=initialHealth=trailLife=high?DuelRules.HighHealth:DuelRules.Health;
            actor.direction=actor.spriteDirection=-1;
            actor.Bottom=ground+new Vector2(279,0);
            actor.target=Main.myPlayer;
            actor.velocity=Vector2.Zero;
            position=startPoint=destination=actor.Center;
            Array.Fill(motion,position);
        }
        private void ClearBlades()
        {
            foreach(var shot in blades)if(shot.Active)shot.P.active=false;
            blades.Clear();
            arrow=null;
        }
        internal void Clear()
        {
            if(Owns(Boss)) Boss.active=false;
            ClearBlades();
        }
        internal void Carry(Vector2 to)
        {
            if(!Reeling || Rules.Ended || !Owns(Boss) || game.VoidHeld(Boss))return;
            to.X=Math.Clamp(to.X,ground.X-625,ground.X+1302);
            to.Y=Math.Clamp(to.Y,ground.Y-278,ground.Y-Boss.height*.5f);
            Boss.Center=to;
            Boss.velocity=Vector2.Zero;
        }
        internal void TookDamage(int loss,bool black)
        {
            if(Rules.Ended)return;
            if(black && !game.VoidHeld(Boss) && !Rules.Locked && Arrow==null &&
                beat is not (DuelBeat.Shrine or DuelBeat.Arrival)) Reeling=true;
            lastHit=game.battleFrame;
            trailLife=Math.Max(trailLife,Math.Min(initialHealth,Boss.life+loss));
            trailTick=game.battleFrame;
            if (!Boss.active || Boss.life<=0)Finish(true);
        }
        private void Finish(bool won)
        {
            if(Rules.Ended)return;
            ending=position;
            Rules.End(won);
            Held=false;
            Clear();
            if(!won)
            {
                game.CancelPractice();
                game.melee?.Interrupt();
                game.ink?.Interrupt();
            }
            game.Shake(new Vector2(1,-.37f),won?5f:3f);
            sound.Cue(won?"Knell":"Collapse",position,won?.52f:.68f,won?.05f:-.34f);
        }
        private Blade Fire(Vector2 origin,Vector2 v,bool fire=false)
        {
            if(blades.Count>=72)return null;
            var p=Projectile.NewProjectileDirect(new EntitySource_Misc("RoofDuel.Technique"),
                origin,v,kind,14,0,Main.myPlayer);
            if(p==null || !p.active || p.whoAmI>=Main.maxProjectiles || p.type!=kind)return null;
            var entry=new Blade{P=p,Id=p.identity,Part=p.ModProjectile};
            if(fire){p.width=p.height=18;p.Center=origin;p.timeLeft=100;}
            blades.Add(entry);
            Shots++;
            return entry;
        }
        private void Fan(int count,float width,bool curtain)
        {
            Vector2 origin=position+new Vector2(side*21,-4);
            if(curtain)
            {
                int k=(age-12)/22;
                var v=new Vector2((k%2==0?1:-1)*(220+21*(k%3)), -96-(k%3)*54);
                origin=player.Center+v;
            }
            var aim=(player.Center-origin).SafeNormalize(new Vector2(side,0));
            for(int j=0;j<count;j++)
            {
                float a=(j-(count-1)*.5f)*width;
                Fire(origin,aim.RotatedBy(a)*(curtain?10.7f:9.8f));
            }
            sound.Cue(curtain?"Edge":count<3?"Edge":"Carve",origin,curtain?.34f:.50f,(age%27)*.015f-.22f);
        }
        private void Enter()
        {
            startPoint=position;destination=position;landed=-200;
            float baseY=ground.Y-Boss.height*.5f;
            side=player.Center.X<position.X?-1:1;
            Vector2 Spot(float distance,float up=0)
            {
                int sign=-side;
                float x=player.Center.X+distance*sign;
                if(x<ground.X-625 || x>ground.X+1302)x=player.Center.X-distance*sign;
                return new Vector2(Math.Clamp(x,ground.X-625,ground.X+1302),baseY-up);
            }
            switch(beat)
            {
                case DuelBeat.Arrival:
                    sound.Cue("Knell",position,.55f,-.27f);break;
                case DuelBeat.Cleave:
                    destination=Spot(51);
                    sound.Cue("Step",position,.34f,-.26f); break;
                case DuelBeat.WorldCut:
                    destination=Spot(202);
                    sound.Cue("Vacuum",position,.41f,-.25f);break;
                case DuelBeat.Shrine:
                    destination=Spot(242,56);
                    sound.Cue("Knell",position,.70f,-.11f);break;
                case DuelBeat.Barrage:
                    destination=Spot(152);break;
                case DuelBeat.Furnace:
                    extinguished=flameHit=false;
                    arrow=null;
                    destination=Spot(234,107);
                    sound.Cue("Ignite",position,.59f,-.1f);break;
            }
        }
        private void StepMotion()
        {
            if(age==1)Enter();
            for(int i=motion.Length-1;i>0;i--)motion[i]=motion[i-1];
            motion[0]=position;
            var aim=player.Center-position;
            if(Math.Abs(aim.X)>3 && (!Rules.Special || Rules.Targeting) && !(beat==DuelBeat.Cleave && age>16))
                side=aim.X<0?-1:1;
            if (game.melee?.Tracking(Boss)==true)return;
            float k=age;
            float rest=ground.Y-Boss.height*.5f;
            switch(beat)
            {
                case DuelBeat.Arrival:
                    position=destination-Vector2.UnitY*(54*(1-Ease01(k/56)));break;
                case DuelBeat.Dismantle:
                    if(aim.Length()>359)position.X+=side*3.6f;
                    position.Y=MathHelper.Lerp(position.Y,rest,.1f);break;
                case DuelBeat.Cleave:
                    if(age<18)
                    {
                        int direction=side;
                        float x=Math.Clamp(player.Center.X-direction*46,ground.X-625,ground.X+1302);
                        destination=new(x,rest);
                    }
                    float p=Ease01((k-17)/15f);
                    position=Vector2.Lerp(startPoint,destination,p)-Vector2.UnitY*(12*MathF.Sin(p*MathF.PI));
                    break;
                case DuelBeat.WorldCut:
                    float escape=Ease01(k/19f);
                    position=Vector2.Lerp(startPoint,destination,escape)-Vector2.UnitY*(56*MathF.Sin(escape*MathF.PI));break;
                case DuelBeat.Shrine:
                    position=Vector2.Lerp(startPoint,destination,Ease01(k/54))-
                        Vector2.UnitY*MathF.Sin((k-54)/21f)*4*Ease01(k/54);break;
                case DuelBeat.Barrage:
                    position=Vector2.Lerp(startPoint,destination,Ease01(k/28f));
                    if(k>110 && aim.Length()>300)position.X+=side*(k-110)*.94f;
                    break;
                case DuelBeat.Furnace:
                    position=Vector2.Lerp(startPoint,destination,Ease01(k/33f));
                    if(k>154)position.Y=MathHelper.Lerp(destination.Y,rest,Ease01((k-154)/40f));
                    break;
            }
            position.X=Math.Clamp(position.X,ground.X-626,ground.X+1304);
        }
        private void Harm()
        {
            bool fire=beat==DuelBeat.Furnace;
            if(fire && (extinguished || Arrow==null))
            {
                if(!extinguished)Snuffed++;
                extinguished=true;
                return;
            }
            if(fire){arrow.P.active=false;arrow=null;flameHit=true;}
            attack=target;
            landed=time;
            sound.Cue(fire?"Inferno":"Sever",target,fire?.91f:.83f);
            game.Shake(fire?-Vector2.UnitY:new Vector2(Rules.Slope,1),fire?7.2f:6.4f);
            if(!Rules.Contact(player.Center.X,player.Center.Y,player.width*.5f,player.height*.5f))
            {
                Dodges++;
                return;
            }
            int prior=player.statLife;
            Striking=true;
            try
            {
                player.Hurt(PlayerDeathReason.ByCustomReason(NetworkText.FromLiteral("FocusLab")),fire?39:31,0);
            }
            finally{Striking=false;}
            if(player.statLife>=prior && !Knockout)return;
            Wounds++;
            injured=game.battleFrame;
            injuredAt=player.Center;
            // Only an unfinished seal can be broken. A committed spell,
            // including a live Blue steering session, survives the hit.
            if(game.trial.Focusing){game.CancelPractice();Breaks++;}
            game.ink?.Interrupt();game.melee?.Interrupt();
            if(Knockout || player.statLife<=1)Finish(false);
        }
        internal void Step()
        {
            if(Rules.Ended){Rules.Step(false,0,initialHealth,0,0);return;}
            if(!Owns(Boss) || !Boss.active || Boss.life<=0){Finish(true);return;}
            Boss.localAI[3]=0;Boss.timeLeft=600;Boss.velocity=Vector2.Zero;
            for(int i=blades.Count-1;i>=0;i--)if(!blades[i].Active)blades.RemoveAt(i);
            if(arrow!=null && Arrow==null){arrow=null;extinguished=true;Snuffed++;}
            if(Reeling)
            {
                for(int j=motion.Length-1;j>0;j--)motion[j]=motion[j-1];
                motion[0]=position;
                position=Boss.Center;
                if(game.melee?.Tracking(Boss)!=true)
                {
                    Reeling=false;
                    Rules.BreakStance();
                }
            }
            bool now=game.VoidHeld(Boss);
            if(now)Frozen++;
            // A suspended strike may be a single tick from resolving. Show
            // its fixed warning again on thaw, without re-aiming it.
            if(Held && !now && Rules.Locked && Rules.Countdown<30 && arrow==null)
                thaw=30-Rules.Countdown;
            Held=now;
            HoldArrow=Blocked || Held || Reeling || game.melee?.CutAge>=0 || thaw>0;
            // The field edge can catch the arrow while its caster remains
            // outside. A held projectile never explodes at an empty mark.
            bool paused=HoldArrow || (Arrow!=null && game.VoidHeld(Arrow));
            if (!Held && thaw>0 && !Blocked)thaw--;
            if(game.battleFrame-trailTick>10)trailLife=Math.Max(Boss.life,trailLife-Math.Max(initialHealth/46,1));
            if(!Rules.Step(paused,Boss.life,initialHealth,player.Center.X,player.Center.Y))return;
            StepMotion();
            Boss.Center=position;
            Boss.direction=Boss.spriteDirection=side;
            if(Rules.LockNow)
            {
                side=Rules.TargetX<position.X?-1:1;
                sound.Cue("DrawSteel",target,.72f,beat==DuelBeat.WorldCut?-.09f:.16f);
                sound.Cue("Signal",target,.42f,-.43f);
            }
            if(beat==DuelBeat.Arrival && age==53){game.Shake(Vector2.UnitY,3.8f);sound.Cue("Step",position,.68f,-.32f);}
            if(beat==DuelBeat.Dismantle && age is 18 or 48 or 76 or 93)Fan(age==18?1:3,.143f,false);
            if(beat==DuelBeat.Cleave)
            {
                if(age==17)sound.Cue("Step",position,.48f,.05f);
                if(age==32 || age==47){Fan(3,.24f,false);game.Shake(Vector2.UnitX,2.5f);}
            }
            if(beat==DuelBeat.Shrine && age==61)
            {
                sound.Cue("Crush",position,.63f,-.35f); game.Shake(Vector2.UnitY,6.7f);
            }
            if(beat==DuelBeat.Barrage && age>=12 && age<151 && (age-12)%22==0)Fan(5,.091f,true);
            if(beat==DuelBeat.Furnace && age==DuelRules.FireLaunch)
            {
                fireSource=position+new Vector2(side*34,-4);
                arrow=Fire(fireSource,(target-fireSource)/(DuelRules.FireHit-DuelRules.FireLaunch),true);
                sound.Cue("Carve",fireSource,.64f,-.48f);
                game.Shake(new Vector2(-side,0),3.6f);
            }
            if(Rules.Impact)Harm();
        }
    }
}
