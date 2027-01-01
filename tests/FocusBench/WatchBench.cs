using System;
using Terraria;
using FocusProbe;

namespace FocusBench;

// Only gesture-test uses synthetic tML input. No OS keystrokes, camera or game recording.
public sealed partial class TestSession
{
    private int autoStep, autoShots;
    private double stepAt;
    private string observedAuto;
    private bool autoSteered, autoControl, autoHeld, autoCancelled;
    private void AutoStep(int step)
    {
        autoStep = step;
        stepAt = clock.Elapsed.TotalSeconds;
    }

    private void CheckWatch(FocusSystem f, double t)
    {
        if (!f.AutoCasting || !f.BattleActive || t > 68 || !Main.instance.IsActive)
            throw new InvalidOperationException($"Automatic run interrupted at step {autoStep}, t={t}, focus={Main.instance.IsActive}");
        double since=t-stepAt;
        string state = $"{f.AutoWatching}/{f.AutoPaused}/{f.PracticeStage}/{f.LiveSkill}/{f.PracticeShots}";
        if (observedAuto != state)
        {
            Log($"watch step={autoStep} t={t:F3} {state} ranged={f.InkShots}");
            observedAuto=state;
        }
        if (f.PracticeStage=="Controlling")
        {
            autoControl=true;
            if(Math.Abs(f.PracticeAxis)>.1f) autoSteered=true;
        }
        if (f.PracticeShots != autoShots)
        {
            string[] expected = {"red","purple","blue","void","red","purple"};
            if (f.PracticeShots != autoShots+1 || autoShots >= expected.Length ||
                expected[autoShots] != f.LiveSkill || f.AutoPaused ||
                (autoShots==0 && t<9.3) || (autoShots==3 && !autoCancelled) ||
                (autoShots==5 && (autoStep!=5 || since<3.4)))
                throw new InvalidOperationException($"Unexpected automatic shot {state} step={autoStep} since={since}");
            Log($"auto shot={++autoShots} skill={f.LiveSkill} t={t:F3}");
        }
        if(autoShots==3 && f.LiveSkill=="void" && f.PracticeStage=="Charging")autoHeld=true;
        if(autoHeld && autoShots==3 && f.AutoWatching)autoCancelled=true;
        switch(autoStep)
        {
            case 0:
                if (t>.9 && !f.MeleeMode && f.InkShots >= 3)
                {
                    switchPending=true;
                    AutoStep(1);
                }
                if(t>3)throw new InvalidOperationException("Basic attack blocked during WATCH");
                return;
            case 1:
                if(t<8.8)return;
                if(!f.AutoWatching || !f.MeleeMode || !f.LiveReady || f.Active ||
                   f.PracticeShots!=0 || f.InkShots!=3 || routedSwitches!=2)
                    throw new InvalidOperationException("Watching consumed gameplay or expired");
                Log("PASS idle combat");
                AutoStep(2);
                return;
            case 2:
                if(autoShots==5 && f.PracticeStage=="Charging" && f.LiveSkill=="purple")
                {
                    if(!autoControl || !autoSteered || !autoCancelled)
                        throw new InvalidOperationException("Steering or active cancellation missing");
                    pending=true;
                    AutoStep(3);
                }
                return;
            case 3:
                if(since<.12)return;
                if(!f.AutoPaused || !f.LiveReady || f.AutoWatching || autoShots!=5)
                    throw new InvalidOperationException("G did not revoke the in-flight Purple");
                if(since>.75){pending=true;AutoStep(4);}
                return;
            case 4:
                if(!f.AutoPaused && f.AutoWatching)AutoStep(5);
                return;
            case 5:
                if(autoShots==6 && f.AutoWatching)
                {
                    Main.playerInventory=true;
                    AutoStep(6);
                }
                return;
            case 6:
                if(since<.35)return;
                if(f.AutoWatching || f.AutoPaused)throw new InvalidOperationException("Inventory did not suspend watch");
                Main.playerInventory=false;
                AutoStep(7);
                return;
            case 7:
                if(f.AutoWatching && since>.16){pending=true;AutoStep(8);}
                return;
            case 8:
                if(since<.4)return;
                if(!f.AutoPaused || f.AutoWatching)throw new InvalidOperationException("G failed while idle");
                pending=true;
                AutoStep(9);
                return;
            case 9:
                if(!f.AutoWatching || since<.3)return;
                CheckReset(f);
                f.ToggleLivePractice();
                if(f.AutoWatching || f.PracticeEnabled || f.Active)throw new InvalidOperationException("Watcher survived exit");
                foreach(var npc in meleeTargets)npc.active=false;
                Log("PASS watch");
                stage=10;
                WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
                return;
        }
    }
}
