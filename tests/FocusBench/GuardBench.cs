using System;
using Terraria;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

public sealed class GuardWalker : ModPlayer
{
    public override void SetControls()
    {
        if (Player.whoAmI != Main.myPlayer || !TestSession.ScriptedRange ||
            Environment.GetEnvironmentVariable("FOCUS_TEST_KIND") != "guard-test") return;
        var session = ModContent.GetInstance<TestSession>();
        if (session.GuardSteps <= 0) return;
        session.GuardSteps--;
        Player.controlLeft = true;
    }
}

public sealed partial class TestSession
{
    internal int GuardSteps;
    private NPC[] guardTargets;
    private int guardLife, guardFirstBlocks, guardFrozenAge = -1, guardFrozenTick;
    private bool guardBlock, guardFirst, guardSeal, guardRetry, guardImpact, guardIce, guardMoved;
    private float guardStartX;

    private void AimGuard()
    {
        var aim = guardTargets[2].Center - Main.screenPosition;
        Main.mouseX = (int)aim.X;
        Main.mouseY = (int)aim.Y;
        // Move the test cursor off the inventory before pressing fire, just
        // as the standalone ink trial does. UI clicks require a fresh press.
        Main.mouseLeft = !guardFirst && clock.Elapsed.TotalSeconds > .25;
    }

    private void GuardCheck()
    {
        var f = ModContent.GetInstance<FocusSystem>();
        var player = Main.LocalPlayer;
        if (stage == 3 && clock.Elapsed.TotalSeconds > 1.5 && Main.instance.IsActive)
        {
            guardTargets = new[] { MakeInkTarget(100, -15), MakeInkTarget(280, -60), MakeInkTarget(320, -150) };
            guardTargets[0].damage = guardTargets[0].defDamage = 16;
            f.StartGuardPractice(guardTargets);
            if (!f.GuardEnabled) throw new Exception("No guard range");
            guardLife = player.statLife;
            Log($"Guard range ready life={guardLife}");
            if (ManualRange)
            {
                stage = 10;
                Main.OnPostDraw -= Run;
                return;
            }
            stage = 5;
            clock.Restart();
            return;
        }
        if (stage != 5) return;
        if (clock.Elapsed.TotalSeconds > 20)
            throw new TimeoutException($"Guard stalled hits={f.GuardHits} misses={f.GuardMisses} warning={f.GuardWarning} void={f.VoidTicks} state={f.PracticeStage}");
        if (!f.GuardEnabled || player.dead || f.GuardHits > 1 ||
            (player.statLife < guardLife && (guardRetry || f.GuardHits == 0)))
            throw new Exception("Unexpected damage or guard disabled");

        if (f.GuardHits == 0)
        {
            if (!guardBlock && f.GuardBlocks > 0 && f.GuardContacts > 0 && f.InkDirect > 0)
            {
                guardBlock = true;
                Capture("block");
            }
            if (!guardFirst && f.GuardLocked)
            {
                guardFirst = pending = true;
                guardFirstBlocks = f.GuardBlocks;
                Log($"shots={f.InkShots} direct={f.InkDirect} contactDamage={guardTargets[0].damage} distance={(guardTargets[0].Center - player.Center).Length():F1} cursorOnUI={player.mouseInterface} aim={f.PracticeAim}");
                if (f.InkShots < 3 || f.InkDirect == 0 || guardTargets[0].damage <= 0 ||
                    (guardTargets[0].Center - player.Center).Length() < 47.9f)
                    throw new Exception("Outgoing fire, positive contact damage or separation missing");
                Log($"guard lock blocks={guardFirstBlocks} contacts={f.GuardContacts} life={player.statLife} inkHits={f.InkDirect} gap={(guardTargets[0].Center - player.Center).Length():F1}");
            }
            if (!guardSeal && f.GuardLocked && f.GuardWarning >= 79 && f.PracticeStage == "Charging")
            {
                guardSeal = true;
                Capture("locked");
            }
            return;
        }

        if (!guardRetry)
        {
            Log($"guard hit life={player.statLife}/{guardLife} blocked={f.GuardBlocks} sameFrame={f.GuardHitBlocks} interrupts={f.GuardInterrupts} state={f.PracticeStage}");
            if (!guardBlock || !guardSeal || player.statLife >= guardLife || f.GuardHitBlocks < 1 ||
                f.GuardInterrupts != 1 || f.PracticeStage != "Idle" || f.PracticeShots != 0)
                throw new Exception("Expected one warned hit interrupting the first seal");
            guardRetry = pending = true;
        }
        guardLife = player.statLife; // Natural regeneration is allowed. A second drop is not.
        if (!guardImpact && f.GuardFxAge >= 2 && f.GuardMisses == 0)
        {
            guardImpact = true;
            Capture("hit");
        }
        if (f.GuardFrozen && f.GuardWarning >= 0)
        {
            if (guardFrozenAge < 0)
            {
                guardFrozenAge = f.GuardWarning;
                guardFrozenTick = f.VoidTicks;
                Log($"guard frozen warning={guardFrozenAge} tick={guardFrozenTick}");
            }
            if (guardFrozenAge != f.GuardWarning || f.GuardMisses != 0 || f.PracticeShots != 1)
                throw new Exception("Warning advanced or resolved while frozen");
            if (!guardIce && f.VoidTicks - guardFrozenTick >= 60)
            {
                guardIce = true;
                Capture("frozen");
            }
            return;
        }
        if (guardIce && !guardMoved && f.GuardLocked)
        {
            guardMoved = true;
            guardStartX = player.Center.X;
            GuardSteps = 30;
            Log($"guard dodge warning={f.GuardWarning} x={guardStartX:F1}");
        }
        if (f.GuardMisses == 0 || f.GuardFxAge < 2) return;
        float dx = guardStartX - player.Center.X;
        Log($"guard end hits={f.GuardHits} misses={f.GuardMisses} interrupts={f.GuardInterrupts} shots={f.PracticeShots} blocks={f.GuardBlocks} contacts={f.GuardContacts} left={dx:F1} life={player.statLife}");
        if (!guardImpact || !guardMoved || dx < 10 || f.GuardMisses != 1 || f.GuardInterrupts != 1 ||
            f.PracticeShots != 1 || f.GuardBlocks <= guardFirstBlocks + f.GuardHitBlocks)
            throw new Exception("Guard recovery or dodge failed");
        Capture("dodge");
        f.StopGuardPractice();
        foreach (var n in guardTargets) n.active = false;
        if (f.GuardEnabled || f.Active) throw new Exception("Guard range did not stop");
        Log("PASS guard");
        stage = 10;
        WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
    }
}
