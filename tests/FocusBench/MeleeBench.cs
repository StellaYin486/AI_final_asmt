using System;
using System.Collections.Generic;
using System.IO;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.GameInput;
using Terraria.ID;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

// Loaded by the disposable FocusLab client only. Manual play never enters the
// input driver or the capture path. This never sends input to macOS.
public sealed partial class TestSession
{
    private NPC[] meleeTargets;
    private bool meleeDown;
    private int meleeClicks, meleeIdle, meleeTicks, meleeSteps, meleeDrops, meleeBasics;
    private int meleeLife = DummyLife, meleeFilmIndex, meleeLastFilmTick = -2;
    private string meleeLastStage;
    private int switchTick, routedSwitches;
    private bool switchPending;
    private string expectedFeedback;
    private int feedbackTicks;
    private bool reachedRecovery, triedEarly, restarted;
    private readonly HashSet<string> meleeStills = new();
    private readonly bool meleeFilm = Environment.GetEnvironmentVariable("FOCUS_MELEE_RECORD") == "1";

    private void PrepareMeleeLane()
    {
        if (!IsTest || Main.netMode != NetmodeID.SinglePlayer || Main.worldName != TestName)
            throw new InvalidOperationException("Expected isolated single-player FocusLab");
        var p = Main.LocalPlayer;
        int middle = (int)(p.Center.X / 16);
        int left = middle - 42, right = middle + 84;
        int row = (int)(p.Bottom.Y / 16) - 4;
        // Keep vanilla shoreline spray and critters below the painted city
        // even at minimum zoom. No terrain or water is removed.
        if(mode is "gesture-range" or "gesture-test")row-=34;
        // Find a clear strip above the terrain instead of removing scenery.
        for (; row > 48; row--)
        {
            bool clear = true;
            for (int x = left; x <= right && clear; x++)
                for (int y = row; y >= row - 24; y--)
                {
                    var tile = Main.tile[x, y];
                    if (tile.HasTile || tile.LiquidAmount > 0) { clear = false; break; }
                }
            if (clear) break;
        }
        if (row <= 48) throw new InvalidOperationException("No open lane above FocusLab");
        for (int x = left; x <= right; x++)
        {
            var tile = Main.tile[x, row];
            tile.ResetToType(TileID.WoodBlock);
        }
        for (int x = left; x <= right; x++) WorldGen.SquareTileFrame(x, row);
        p.Bottom = new Vector2(middle * 16 + 8, row * 16);
        p.fallStart = (int)(p.position.Y / 16);
        p.velocity = Vector2.Zero;
        p.ChangeDir(1);
        Log($"Melee lane x={left}..{right} row={row} rightSpace={(right - middle) * 16}");
    }

    private void AimMelee()
    {
        var aim = (expectedFeedback == null ? Main.LocalPlayer.Center + new Vector2(130, 0)
            : meleeTargets[0].Center) - Main.screenPosition;
        Main.mouseX = (int)aim.X;
        Main.mouseY = (int)aim.Y;
        Main.mouseLeft = meleeDown;
    }

    // Decide the next input at the end of each world update. Drawing can
    // skip frames and never gets to begin or extend a simulated click.
    private void MeleeTick()
    {
        var f = ModContent.GetInstance<FocusSystem>();
        if (expectedFeedback != null) { FeedbackTick(f); return; }
        var n = meleeTargets[0];
        meleeTicks++;
        string phase = f.MeleeStage;
        if (phase == "Basic") meleeSteps |= 1 << (f.MeleeStep - 1);
        if (phase != meleeLastStage || meleeLife != n.life)
        {
            Log($"melee tick={meleeTicks} phase={phase} step={f.MeleeStep} age={f.MeleeFrame} life={n.life} hits={f.MeleeHits} flashes={f.MeleeFlashes} chain={f.MeleeChain} windows={f.MeleeWindows} dx={n.Center.X - Main.LocalPlayer.Center.X:F1}");
            if (n.life < meleeLife)
            {
                meleeDrops++;
                if (phase is "Basic" or "Recovery") meleeBasics++;
            }
            meleeLife = n.life;
            meleeLastStage = phase;
        }
        if (phase == "Basic" && f.MeleeStep == 4) meleeDown = false;
        if (phase == "Window" && f.MeleeFrame >= 6 && meleeClicks < f.MeleeWindows && meleeClicks < 4)
        {
            meleeDown = true;
            Log($"melee click={++meleeClicks} tick={meleeTicks} window={f.MeleeWindows} age={f.MeleeFrame}");
        }
        else if (meleeClicks > 0) meleeDown = false;
        if (phase == "Idle" && meleeSteps != 0) meleeIdle++;
        else meleeIdle = 0;
    }

    private void MeleeStill(string name)
    {
        if (meleeStills.Add(name)) Capture("melee-" + name);
    }

    private void FeedMeleeSwitch()
    {
        var aim = meleeTargets[0].Center - Main.screenPosition;
        Main.mouseX = (int)aim.X;
        Main.mouseY = (int)aim.Y;
        // Leave a released frame after switching; a carried hold must not fire.
        Main.mouseLeft = stage == 7 && (mode!="gesture-test" || clock.Elapsed.TotalSeconds>.12)
            && ModContent.GetInstance<FocusSystem>().InkShots < 3;
        if (!switchPending) return;
        switchPending = false;
        const string id = "FocusProbe/ChangeAttack";
        var keyboard = PlayerInput.CurrentProfile.InputModes[InputMode.Keyboard];
        if (!keyboard.KeyStatus.TryGetValue(id, out var keys) || !keys.Contains("V"))
        {
            Log("Missing V binding for " + id);
            return;
        }
        keyboard.Processkey(PlayerInput.Triggers.Current, "V", InputMode.Keyboard);
        keyboard.Processkey(PlayerInput.Triggers.JustPressed, "V", InputMode.Keyboard);
        bool routed = PlayerInput.Triggers.JustPressed.KeyStatus[id];
        if (routed) routedSwitches++;
        Log($"melee switch stage={stage} binding={string.Join(",", keys)} routed={routed} left={Main.mouseLeft}");
    }

    private void MeleeCheck()
    {
        var f = ModContent.GetInstance<FocusSystem>();
        if (stage == 3 && clock.Elapsed.TotalSeconds > 1.5 && Main.instance.IsActive)
        {
            PrepareMeleeLane();
            // Keep the two distant targets behind the player so that neither
            // can intercept the fourth strike or its delayed aftershocks.
            meleeTargets = new[] { MakeInkTarget(46, 0), MakeInkTarget(-220, -55), MakeInkTarget(-328, -125) };
            f.StartMeleePractice(meleeTargets);
            if (!f.MeleeEnabled || !f.MeleeMode) throw new InvalidOperationException("No melee range");
            Log($"Melee range ready hints={FocusSystem.MeleeHintsEnabled}");
            if (ManualRange)
            {
                if (FocusSystem.MeleeHintsEnabled)
                    Main.NewText("右侧近靶 · 按住左键到蓝球出现后松开，蓝光亮起时单击。V 切换远近。", 166, 236, 255);
                stage = 10;
                Main.OnPostDraw -= Run;
                return;
            }
            if (meleeFilm) Directory.CreateDirectory(Path.Combine(Main.SavePath, "frames"));
            stage = 4;
            clock.Restart();
            return;
        }
        if (stage == 4 && clock.Elapsed.TotalSeconds > .7 && Main.instance.IsActive)
        {
            stage = 5;
            meleeDown = true;
            clock.Restart();
            return;
        }
        if (stage is >= 6 and <= 8) { CheckMeleeSwitch(f); return; }
        if (stage != 5) return;
        if (f.MeleeStage == "Basic" && f.MeleeStep == 3 && f.MeleeFrame is 15 or 16)
            MeleeStill("kick");
        if (expectedFeedback != null) { CheckFeedback(f); return; }
        // Reading and compressing hundreds of backbuffer frames can cost
        // more wall time than the replay. The tick budget stays identical.
        if (meleeTicks > 850 || clock.Elapsed.TotalSeconds > (meleeFilm ? 145 : 100))
            throw new TimeoutException($"Melee stalled phase={f.MeleeStage} age={f.MeleeFrame} clicks={meleeClicks}");
        if (!f.MeleeEnabled || !f.MeleeMode || !meleeTargets[0].active || Main.LocalPlayer.dead ||
            f.MeleeWindows > 4 || f.MeleeFlashes > 4)
            throw new InvalidOperationException("Melee mode, target, or maximum chain violated");
        if (meleeFilm && meleeTicks - meleeLastFilmTick >= 2)
        {
            Capture($"frames/{meleeFilmIndex++:D4}");
            meleeLastFilmTick = meleeTicks;
        }
        switch (f.MeleeStage)
        {
            case "Basic" when f.MeleeStep == 4 && f.MeleeFrame >= 30: MeleeStill("charge"); break;
            case "Recovery" when f.MeleeFrame >= 3: MeleeStill("blast"); break;
            case "Window": MeleeStill("window"); break;
            case "Chase" when f.MeleeChain > 0 && f.MeleeFrame >= 12: MeleeStill("chase"); break;
            case "Impact" when f.MeleeFrame >= 4: MeleeStill("impact"); break;
            case "Finale" when f.MeleeFrame >= 55: MeleeStill("slam"); break;
            case "Finale" when f.MeleeFrame >= 40: MeleeStill("trail"); break;
        }
        if (f.MeleeCutAge >= 18) MeleeStill("cut");
        if (meleeIdle < 60) return; // Wait through another whole recovery for an accidental fifth cue.
        Main.mouseLeft = meleeDown = false;
        MeleeStill("end");
        Log($"melee end steps={meleeSteps} basics={meleeBasics} lifeDrops={meleeDrops} loss={DummyLife-meleeLife} windows={f.MeleeWindows} clicks={meleeClicks} flashes={f.MeleeFlashes} idle={meleeIdle} recorded={meleeFilmIndex}");
        if (meleeSteps != 15 || meleeBasics != 4 || meleeDrops != 8 || DummyLife - meleeLife != 492 ||
            meleeClicks != 4 || f.MeleeWindows != 4 || f.MeleeFlashes != 4 || f.MeleeChain != 0)
            throw new InvalidOperationException("Four-hit opener or four-flash chain failed");
        float dx = meleeTargets[0].Center.X - Main.LocalPlayer.Center.X;
        if (dx >= 0 || f.InkShots != 0 || f.InkDirect != 0)
            throw new InvalidOperationException($"Expected reset dummy on left and no prior shots, dx={dx}");
        Log($"melee switch start dx={dx:F1} life={meleeLife}");
        stage = 6;
        switchTick = world;
        switchPending = true;
        clock.Restart();
    }

    private void CheckMeleeSwitch(FocusSystem f)
    {
        var target = meleeTargets[0];
        if (!target.active || !f.MeleeEnabled || !f.InkEnabled || clock.Elapsed.TotalSeconds > 8)
            throw new InvalidOperationException($"Switch failed stage={stage} melee={f.MeleeMode} shots={f.InkShots} direct={f.InkDirect} life={target.life}");
        if (world - switchTick < 3) return;
        if (stage == 6)
        {
            if (routedSwitches != 1 || f.MeleeMode || Main.mouseLeft)
                throw new InvalidOperationException("V did not enter ranged mode with mouse released");
            Log("melee switch ranged");
            stage = 7;
            return;
        }
        if (stage == 7)
        {
            if (f.InkHeavyAge < 5) return;
            Log($"melee ranged shots={f.InkShots} direct={f.InkDirect} loss={meleeLife-target.life} left={Main.mouseLeft}");
            if (f.MeleeMode || f.InkShots != 3 || f.InkDirect != 3 || target.life >= meleeLife || Main.mouseLeft)
                throw new InvalidOperationException("Ranged volley or mouse release failed");
            stage = 8;
            switchTick = world;
            switchPending = true;
            return;
        }
        if (routedSwitches != 2 || !f.MeleeMode || f.MeleeStage != "Idle" || Main.mouseLeft ||
            f.InkShots != 3 || f.MeleeWindows != 4 || f.MeleeFlashes != 4)
            throw new InvalidOperationException("V did not return to idle melee cleanly");
        Log("melee switch back to idle melee, routed V twice");
        BeginFeedback(f, "Held");
    }

    // Run after the recorded chain and V checks. Each exercise starts with
    // a fresh sequence so a prior feedback banner cannot satisfy this one.
    private void BeginFeedback(FocusSystem f, string expected)
    {
        f.StopMeleePractice();
        Main.mouseLeft = meleeDown = false;
        f.StartMeleePractice(meleeTargets);
        if (!f.MeleeMode || f.MeleeFeedback != "None" || f.MeleeWindows != 0)
            throw new InvalidOperationException($"Failed to reset melee for {expected}");
        expectedFeedback = expected;
        previousAction = null;
        previousCueDraws = 0;
        feedbackTicks = 0;
        reachedRecovery = triedEarly = restarted = false;
        stage = 5;
        clock.Restart();
    }

    private void FeedbackTick(FocusSystem f)
    {
        TrackManualMelee();
        if (++feedbackTicks == 3) meleeDown = true;
        if (f.MeleeStage == "Basic" && f.MeleeStep == 4 && expectedFeedback != "Held")
            meleeDown = false;
        if (f.MeleeStage == "Recovery")
        {
            reachedRecovery = true;
            if (expectedFeedback == "Early")
            {
                // One fresh click, far before the first blue frame.
                meleeDown = f.MeleeFrame == 8;
                triedEarly |= meleeDown;
            }
        }
        if (reachedRecovery && f.MeleeStage == "Basic" && f.MeleeStep == 1)
        {
            restarted = true;
            meleeDown = false;
        }
    }

    private void CheckFeedback(FocusSystem f)
    {
        string feedback = f.MeleeFeedback;
        if (!f.MeleeMode || f.MeleeFlashes != 0 || f.InkShots != 0 || feedbackTicks > 240 ||
            clock.Elapsed.TotalSeconds > 12 || (feedback != "None" && feedback != expectedFeedback))
            throw new InvalidOperationException($"Expected {expectedFeedback}, got {feedback}, phase={f.MeleeStage} windows={f.MeleeWindows}");
        if (feedback != expectedFeedback) return;
        bool expired = feedback == "Expired";
        bool correctEnd = expired ? !restarted && f.MeleeStage == "Idle" && f.MeleeWindows == 1 && f.MeleeCueDraws > 0
            : restarted && f.MeleeWindows == 0 && f.MeleeCueDraws == 0;
        if (!reachedRecovery || triedEarly != (feedback == "Early") || !correctEnd)
            throw new InvalidOperationException($"Unexpected combo outcome for {feedback}");
        MeleeStill(expired ? "timeout" : feedback == "Held" ? "held" : "early");
        Log($"melee feedback={feedback} tick={feedbackTicks} phase={f.MeleeStage} restart={restarted} windows={f.MeleeWindows} flashes={f.MeleeFlashes}");
        if (feedback == "Held") { BeginFeedback(f, "Early"); return; }
        if (feedback == "Early") { BeginFeedback(f, "Expired"); return; }
        if (!meleeStills.Contains("kick")) throw new InvalidOperationException("Missed 3A contact frame");
        f.StopMeleePractice();
        foreach (var n in meleeTargets) n.active = false;
        if (f.MeleeEnabled || f.Active) throw new InvalidOperationException("Melee range did not stop");
        stage = 10;
        Log("PASS melee");
        WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
    }
}
