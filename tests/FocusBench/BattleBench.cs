using System;
using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ID;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

// Only the temporary FocusLab profile owns these replaceable NPCs.
// An occupied NPC slot is never treated as a dead dummy.
public sealed partial class TestSession
{
    private Vector2 laneOrigin;
    private readonly int[] cooldown=new int[3];
    private readonly List<Action> details=new();
    private readonly HashSet<string> taken=new();
    private int priorHits,priorKills;
    private NPC NewBattleTarget(int index)
    {
        var unit=Main.LocalPlayer.MountedCenter;
        Vector2 offset=index switch { 0=>new Vector2(-46,0),1=>new Vector2(216,-52),_=>new Vector2(288,-164)};
        var n=MakeInkTarget((int)(laneOrigin.X+offset.X-unit.X),(int)(laneOrigin.Y+offset.Y-unit.Y));
        n.life=n.lifeMax=index switch { 0=>24000, 1=>10500, _=>85000 };
        n.knockBackResist=.9f;
        n.defense=n.defDefense=0;
        return n;
    }

    private void StepBattleBench()
    {
        if (!IsTest || Main.gameMenu || Main.worldName!=TestName || meleeTargets==null ||
            mode is not ("gesture-test" or "gesture-range")) return;
        var f=ModContent.GetInstance<FocusSystem>();
        if (!f.BattleActive)return;
        if (f.DuelActive){TrackDuel(f);return;}
        if (mode=="gesture-test")
        {
            if(stage==6)MeleeTick();
            if(stage is 4 or 5 && Stress)
            {
                try {CombatStress(f);}
                catch(Exception ex) {stage=-1;Log(ex.ToString()); Main.instance.Exit();return;}
            }
        }
        if (priorHits!=f.BattleHits || priorKills!=f.BattleKills)
        {
            priorHits=f.BattleHits;
            priorKills=f.BattleKills;
            Log($"battle hits={f.BattleHits} kills={f.BattleKills} hp={meleeTargets[0].life},{meleeTargets[1].life},{meleeTargets[2].life} red={f.RedHits} core={f.HeartHits} rim={f.EdgeHits} tear={f.TearHits} blue={f.PulseHits}");
        }
        for(int i=0;i<3;i++)
        {
            NPC n=meleeTargets[i];
            if (n!=null && n.active && n.life>0 && Main.npc[n.whoAmI]==n &&
                n.type==NPCID.BlueSlime && n.aiStyle==-1)continue;
            if (++cooldown[i]<(i==1?96:118)) continue;
            meleeTargets[i]=NewBattleTarget(i);
            cooldown[i]=0;
            Log($"battle dummy {i} restored");
        }
    }

    private void ExtraShot(string name)
    {
        if (ManualRange || !taken.Add(name))return;
        details.Add(Snapshot("battle-"+name));
    }

    private void BattleShots(FocusSystem f,double time)
    {
        if(ManualRange)return;
        if (attempt==1 && time>1.1)ExtraShot("idle");
        if (attempt==2 && time is >.76 and <1.09 && Main.LocalPlayer.direction==-1) ExtraShot("left");
        if (f.BlueTicks is >=74 and <=85)ExtraShot("jump");
        if (f.PracticeStage=="Charging")
        {
            if (f.LiveSkill=="purple" && time>.64)ExtraShot("fusion");
            if (time>1.43)ExtraShot("hold-"+f.LiveSkill);
        }
        if (f.PracticeShots>liveShots && f.ReleaseAge is >=1 and <=5)ExtraShot("fire-"+f.LiveSkill);
        if (f.HeartHits>0 && f.PurpleTicks is >=21 and <40) ExtraShot("heart");
        if (f.HeartHits>0 && f.PurpleTicks is >=29 and <48) ExtraShot("power");
        if (f.BlueTicks is >=20 and <=22)ExtraShot("absorbed");
        if (f.VoidTicks is >=66 and <=95)ExtraShot("sky");
        if (f.PulseHits>0 && f.BattleKills>=2)ExtraShot("shatter");
        if (f.VoidTicks is >=250 and <=264)ExtraShot("close");
    }

    private void BeginLiveAttacks(FocusSystem f)
    {
        if (!f.MeleeMode || !f.LiveReady || !firstMeleeMode || f.MotionCount<10 ||
            !taken.Contains("jump") || !taken.Contains("left"))
            throw new InvalidOperationException($"Movement or facing failed motion={f.MotionCount} jump={taken.Contains("jump")} left={taken.Contains("left")}");
        var n=meleeTargets[0];
        if (!n.active)throw new InvalidOperationException("Missing melee dummy");
        n.Center=Main.LocalPlayer.Center+new Vector2(46,0);
        n.velocity=Vector2.Zero;
        n.life=n.lifeMax;
        meleeLife=n.life;
        meleeDown=true;
        stage=6;
        Log("battle melee begins");
        clock.Restart();
    }

    private bool CheckLiveAttacks(FocusSystem f)
    {
        if (stage==6)
        {
            if (meleeTicks>850 || !f.MeleeMode || f.MeleeFlashes>4 || f.MeleeWindows>4)
                throw new InvalidOperationException($"Live melee stalled. {f.MeleeStage} {meleeClicks} clicks {f.MeleeHits} hits.");
            if (f.MeleeCutAge>=18)ExtraShot("fourth");
            switch(f.MeleeStage)
            {
                case "Basic" when f.MeleeStep==3 && f.MeleeFrame is >=15 and <=18: ExtraShot("kick"); break;
                case "Basic" when f.MeleeStep==4 && f.MeleeFrame>=32: ExtraShot("four-a"); break;
                case "Recovery" when f.MeleeFrame>=4: ExtraShot("four-hit");break;
                case "Window":ExtraShot("signal");break;
                case "Impact" when f.MeleeFrame>=4:ExtraShot("black");break;
                case "Chase" when f.MeleeChain==2 && f.MeleeFrame>=15:ExtraShot("echo");break;
                case "Finale" when f.MeleeFrame>=43:ExtraShot("fall");break;
            }
            if (meleeIdle<36)return false;
            if (meleeSteps!=15 || meleeClicks!=4 || f.MeleeFlashes!=4 || f.MeleeWindows!=4 ||
                f.MeleeChain!=0 || f.MeleeHits<8 || meleeDrops!=8 || !taken.Contains("fourth"))
                throw new InvalidOperationException("Four-hit combo in live practice did not finish.");
            Log($"PASS black flash hits={f.MeleeHits} drops={meleeDrops} windows={f.MeleeWindows} flashes={f.MeleeFlashes}");
            meleeTargets[0].Center=Main.LocalPlayer.Center+new Vector2(252,-29);
            meleeTargets[0].velocity=Vector2.Zero;
            Main.mouseLeft=meleeDown=false;
            stage=7;
            switchPending=true;
            clock.Restart();
            return false;
        }
        if (clock.Elapsed.TotalSeconds>5)
            throw new InvalidOperationException($"Ranged attacks stalled. {f.InkShots} shots {f.InkDirect} hits.");
        if(stage==7)
        {
            if(f.InkShots>=3 && f.InkFlightAge>=2) ExtraShot("ink");
            if(f.InkHeavyAge>=4)ExtraShot("ink-hit");
            if (clock.Elapsed.TotalSeconds<1.4)return false;
            if (f.MeleeMode || f.InkShots!=3 || f.InkDirect!=3 || f.HeavyAttacks!=1 || Main.mouseLeft)
                throw new InvalidOperationException($"Live ink volley {f.InkShots} {f.InkDirect} {f.HeavyAttacks}");
            stage=8;
            switchPending=true;
            return false;
        }
        if(switchPending || !f.MeleeMode)return false;
        if(routedSwitches!=4 || f.InkShots!=3 || f.MeleeStage!="Idle" || f.PracticeShots!=5 || !f.LiveReady)
            throw new InvalidOperationException("Switching made spurious attacks");
        Log($"PASS attacks switches={routedSwitches} ink={f.InkDirect} heavy={f.HeavyAttacks} windows={f.MeleeWindows}");
        return true;
    }

    private void VerifyImpact(FocusSystem f)
    {
        string row=$"result poses={f.PoseCount} movement={f.MotionCount} localClips={f.SampleCount} words={f.Words} casts={f.CastWords} cues={f.SoundsStarted} audioFailures={f.SoundFailures} kicks={f.ScreenKicks} hits={f.BattleHits} kills={f.BattleKills} red={f.RedHits} core={f.HeartHits} blue={f.PulseHits} maxHit={f.PeakStrike} merged={f.JoinedPulses} reduced={f.ReducedFx}";
        Log(row);
        VerifyStress(f);
        foreach(var save in details)save();
        if(f.PoseCount<30 || f.BattleKills<2 || f.RedHits<2 || (Stress?f.HeartHits<2:f.HeartHits!=1) ||
            (f.CityEnabled && (f.PeakStrike!=999999 || f.JoinedPulses<3)) ||
            f.PulseHits<3 || f.SoundFailures!=0 || f.SampleCount!=ExpectedLines(8) || f.Words!=ExpectedLines(11) || f.CastWords!=ExpectedLines(5) ||
            f.SoundsStarted<20 || !f.ReducedFx && f.ScreenKicks<5 || f.ReducedFx && f.ScreenKicks!=0)
            throw new Exception("Battle verification failed. "+row);
        Log("PASS impact");
    }
}
