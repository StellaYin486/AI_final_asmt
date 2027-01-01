using System;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

// Both entry points create the same disposable arena. Only gesture-test sends
// inputs. Manual game recording requires the separate opt-in film launcher.
// The game receives no selected skill or trial number before recognition.
public sealed partial class TestSession
{
    private static readonly string[] GestureResults =
        { "timeout", "red", "purple", "blue", "cancel", "void", "red" };

    private int liveShots, liveCaptures;
    private readonly Action[] saveFrames = new Action[5];
    private int liveStationary;
    private bool liveReadySeen, liveLocked, liveEffect, liveFrozen, liveShattered;
    private bool firstMeleeMode, autoProof;

    // Manual diagnostics are limited to state changes. Exclude player input,
    // precise positions, analog values and any range or camera images.
    private void TrackManualGestures()
    {
        if (Main.gameMenu) return;
        var f = ModContent.GetInstance<FocusSystem>();
        string effect = f.BlueClosing ? "Close" :
            f.PracticeStage == "Controlling" ? f.PracticeAxis switch
            {
                > 0 => "Right", < 0 => "Left", _ => "Zero"
            } :
            f.VoidTicks >= 240 ? "Closing" : f.VoidTicks >= 0 ? "Open" : f.PracticeHit;
        string state = f.LivePracticeEnabled
            ? $"state={f.PracticeStage} skill={(string.IsNullOrEmpty(f.LiveSkill) ? "-" : f.LiveSkill)} effect={effect} shots={f.PracticeShots} melee={f.MeleeMode}"
            : "state=Off";
        // Record only mode transitions, never physical keyboard events.
        if (f.AutoCasting) state += $" paused={f.AutoPaused} watching={f.AutoWatching}";
        if (prior == state) return;
        prior = state;
        Log($"manualGesture tick={world} {state} utcMs={CourseNow}");
    }

    private void AimGesture()
    {
        if (switchPending) FeedMeleeSwitch();
        var targetPoint=meleeTargets[2].Center;
        if (attempt==2 && stage==5 && clock.Elapsed.TotalSeconds is >.46 and <1.1)
            targetPoint=Main.LocalPlayer.Center+new Vector2(-225,-109);
        var cursor = targetPoint - Main.screenPosition;
        Main.mouseX = (int)cursor.X;
        Main.mouseY = (int)cursor.Y;
        Main.mouseLeft = autoProof && autoStep == 0 && clock.Elapsed.TotalSeconds>.25 &&
            ModContent.GetInstance<FocusSystem>().InkShots < 3;
    }

    private void GestureCheck()
    {
        var f = ModContent.GetInstance<FocusSystem>();
        double t = clock.Elapsed.TotalSeconds;
        if (stage == 3)
        {
            if (!Main.instance.IsActive || t < 1.5) return;
            PrepareMeleeLane();
            laneOrigin=Main.LocalPlayer.MountedCenter;
            meleeTargets = new[] { NewBattleTarget(0), NewBattleTarget(1), NewBattleTarget(2) };
            f.StartLivePractice(meleeTargets);
            if (!f.LivePracticeEnabled || !f.LiveReady || !f.MeleeEnabled || !f.InkEnabled)
                throw new InvalidOperationException("Combined gesture arena failed to start");
            Log($"Gesture range ready manual={ManualRange} melee={f.MeleeMode}");
            StartCourse(f);
            if (ManualRange)
            {
                stage = 10;
                if (entry is "standard" or "hard") BeginMatch(f,entry=="hard");
                Main.OnPostDraw -= Run;
                return;
            }
            if (Environment.GetEnvironmentVariable("FOCUS_CONTINUOUS")=="1")
            {
                if(!f.AutoCasting) throw new InvalidOperationException("Automatic launch was not armed");
                autoProof=true;
                switchPending=true;
                stage=4;
                clock.Restart();
                return;
            }
            if(ScriptedMatch)
            {
                stage=9;clock.Restart();
                StartFilm(f);
                BeginMatch(f,script=="2");
                return;
            }
            StartFilm(f);
            firstMeleeMode = f.MeleeMode;
            switchPending = true;
            stage = 4;
            clock.Restart();
            return;
        }
        if(autoProof){CheckWatch(f,t);return;}
        if(stage==9 && ScriptedMatch){MatchCheck(f,t);return;}
        if (!f.LivePracticeEnabled || Main.LocalPlayer.dead || t > 23)
            throw new InvalidOperationException($"Gesture stalled at round={attempt} state={f.PracticeStage}");
        if (stage is 6 or 7 or 8)
        {
            if (CheckLiveAttacks(f)) FinishCombinedCheck(f);
            return;
        }
        if (stage == 4)
        {
            if (!Main.instance.IsActive || t < (attempt == 6 ? .07 : .35) || switchPending) return;
            if (attempt == 0 && routedSwitches == 1)
            {
                if (f.MeleeMode == firstMeleeMode)
                    throw new InvalidOperationException("V did not switch modes in gesture practice");
                switchPending = true;
                clock.Restart();
                return;
            }
            if (routedSwitches != 2 || f.MeleeMode != firstMeleeMode || !f.LiveReady)
                throw new InvalidOperationException("Gesture practice did not return to idle after V");
            Main.LocalPlayer.ChangeDir(1);
            Log($"gestureStart={++attempt} shots={f.PracticeShots}");
            liveReadySeen = liveLocked = liveEffect = false;
            prior = null;
            ui = world = afterHit = 0;
            stage = 5;
            pending = true;
            clock.Restart();
            return;
        }

        BattleShots(f,t);
        string result = GestureResults[attempt - 1];
        string expected = result == "cancel" ? "void" : result;
        string state = f.PracticeStage;
        string key = $"{state}/{f.LiveSkill}/{f.PracticeHit}";
        if (prior != key)
        {
            Log($"gesture={attempt} t={t:F3} state={key} shots={f.PracticeShots} world={world} ui={ui}");
            prior = key;
        }
        if (state == "Ready") liveReadySeen = true;
        if (state == "Charging")
        {
            if (f.LiveSkill != expected)
                throw new InvalidOperationException($"Expected {expected}, got {f.LiveSkill}");
            if (result == "void" && !liveLocked) arrow = MakeArrow(true);
            liveLocked = true;
        }
        if (f.PracticeShots > liveShots)
        {
            if (f.PracticeShots != liveShots + 1 || result is "timeout" or "cancel")
                throw new InvalidOperationException($"Unexpected extra cast in round {attempt}");
            ObserveGesture(f, result);
        }
        if (pending || t < .15 || !f.LiveReady || state != "Idle") return;
        if (result == "void" && !liveFrozen) return;
        if (result != "void" && !string.IsNullOrEmpty(f.LiveSkill)) return;
        if (attempt == GestureResults.Length && f.VoidTicks >= 0)
        {
            if (f.VoidTicks >= 240 && f.VoidShattered > 0 && arrow?.active == false) liveShattered = true;
            return;
        }
        bool shouldCast = result is not ("timeout" or "cancel");
        if (shouldCast) liveShots++;
        if (!liveReadySeen || liveLocked != (result != "timeout") || f.Active ||
            liveEffect != shouldCast || f.PracticeShots != liveShots ||
            (result == "timeout" && t < 3.8) ||
            (result == "blue" && (!blueClose || t < 7.84 || liveStationary < 15)) ||
            (result == "void" && !liveFrozen) || (attempt == GestureResults.Length && !liveShattered) ||
            world < 3 || Math.Abs(world - ui) > Math.Max(3, ui / 10))
            throw new InvalidOperationException($"Gesture mismatch round={attempt} ready={liveReadySeen} locked={liveLocked} effect={liveEffect} blueClose={blueClose} frozen={liveFrozen} shattered={liveShattered} world={world} ui={ui} shots={f.PracticeShots} t={t:F2}");

        Log($"gestureEnd={attempt} result={result} shots={f.PracticeShots} elapsedMs={clock.ElapsedMilliseconds} world={world} ui={ui}");
        if (attempt < GestureResults.Length)
        {
            stage = 4;
            clock.Restart();
            return;
        }
        if (liveCaptures != 5 || !sentRepeat)
            throw new InvalidOperationException("Missing gesture screenshot or repeated G");
        BeginLiveAttacks(f);
    }

    private void FinishCombinedCheck(FocusSystem f)
    {
        EndFilm();
        VerifyImpact(f);
        CheckReset(f);
        f.ToggleLivePractice();
        if (f.LivePracticeEnabled || f.PracticeEnabled || f.Active)
            throw new InvalidOperationException("Gesture practice failed to turn off");
        foreach (var npc in meleeTargets) npc.active = false;
        foreach (Action save in saveFrames) save();
        Log("PASS gesture");
        stage = 10;
        WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
    }

    private void ObserveGesture(FocusSystem f, string result)
    {
        switch (result)
        {
            case "red":
                if (f.PracticeHit != "Enemy" || ++afterHit < 5) return;
                break;
            case "purple":
                if (f.PurpleTicks < 20 || f.PurpleContacts < 1) return;
                break;
            case "blue":
                if (f.BlueClosing && !blueClose)
                {
                    blueClose = true;
                    Log($"gestureBlueEnd t={clock.Elapsed.TotalSeconds:F3} stationary={liveStationary} pulses={f.BluePulses}");
                    if (clock.Elapsed.TotalSeconds < 7.84)
                        throw new InvalidOperationException("Blue closed before the recorded hand exit");
                }
                if (f.PracticeStage != "Controlling") return;
                if (clock.Elapsed.TotalSeconds is > 5.9 and < 6.5 && f.PracticeAxis == 0)
                    liveStationary++;
                if (!blueStarted)
                {
                    blueStarted = true;
                    startX = f.PracticeCenter.X;
                    pending = sentRepeat = true;
                    Log("Gesture repeated G during steering");
                }
                if (f.PracticeAxis <= 0 || f.PracticeCenter.X - startX < 8f || f.BluePulses < 1) return;
                break;
            case "void":
                if (f.VoidTicks < 28 || !f.VoidHeld(meleeTargets[2]) || arrow == null || !f.VoidHeld(arrow)) return;
                liveFrozen = true;
                break;
            default: throw new InvalidOperationException("Unexpected gesture");
        }
        if (liveEffect) return;
        liveEffect = true;
        if (attempt == GestureResults.Length)
        {
            if (!f.VoidHeld(meleeTargets[2]) || arrow == null || !f.VoidHeld(arrow))
                throw new InvalidOperationException("Red hit after the freeze ended");
            Log($"gestureOverlap Red hit in Void tick={f.VoidTicks} shots={f.PracticeShots}");
            result = "void-red";
        }
        saveFrames[liveCaptures++] = Snapshot("gesture-" + result);
    }
}
