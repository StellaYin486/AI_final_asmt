using System;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.DataStructures;
using Terraria.ID;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

public sealed partial class TestSession
{
    private const int DummyLife = 3000;
    private NPC[] inkTargets;
    private bool shooting, gotFlight, gotBurst, gotArea, gotCrit, sentFirstG, inkRepeated;
    private int inkTick, counted, firstShot;
    private double recognitionAt = -1;
    private static int ExampleSeed()
    {
        // Force a reproducible ordinary volley, then one with a heavy crit.
        // The interactive range never uses this seed.
        for (int seed = 0; seed < 10000; ++seed)
        {
            var roll = new Random(seed);
            int i = 0;
            while (i < 7 && (roll.Next(100) < 20) == (i == 5)) i++;
            if (i == 7) return seed;
        }
        throw new Exception("Missing seeded case");
    }

    private NPC MakeInkTarget(int x, int y)
    {
        var p = Main.LocalPlayer.MountedCenter + new Vector2(x, y);
        var n = NPC.NewNPCDirect(new EntitySource_Misc("FocusBench"), p, NPCID.BlueSlime);
        n.Center = p;
        n.aiStyle = -1;
        n.noGravity = true;
        n.velocity = Vector2.Zero;
        n.life = n.lifeMax = DummyLife;
        n.damage = n.defDamage = 0;
        n.timeLeft = 99999;
        return n;
    }

    private void AimInk()
    {
        if (inkTargets == null) return;
        Vector2 p = inkTargets[0].Center - Main.screenPosition;
        Main.mouseX = (int)p.X;
        Main.mouseY = (int)p.Y;
        Main.mouseLeft = shooting;
    }

    public override void PostUpdateEverything()
    {
        if (mode=="gesture-range" && stage==10 && IsTest && !Main.gameMenu && Main.worldName==TestName)
            CheckDrop();
        FlushMatch();
        StepBattleBench();
        if (mode == "gesture-range" && stage == 10 && IsTest) TrackManualGestures();
        if (mode == "melee-range" && stage == 10 && IsTest) TrackManualMelee();
        if (mode == "melee-test" && stage == 5 && IsTest) MeleeTick();
        if (mode != "ink-test" || !IsTest || stage != 5) return;
        inkTick++;
        var f = ModContent.GetInstance<FocusSystem>();
        if (f.InkShots == counted) return;
        int[] expected = {0, 9, 21, 48, 57, 69, 96};
        if (counted == 0) firstShot = inkTick;
        Log($"shot={f.InkShots} tick={inkTick-firstShot} direct={f.InkDirect} splash={f.InkSplash}");
        if (counted >= expected.Length || inkTick-firstShot != expected[counted++])
            throw new Exception("Cadence or G interruption failed");
        if (counted == 7) sentFirstG = pending = true;
    }

    private void InkCheck()
    {
        var f = ModContent.GetInstance<FocusSystem>();
        double t = clock.Elapsed.TotalSeconds;
        if (stage == 3 && t > 1.5 && Main.instance.IsActive)
        {
            inkTargets = new[] {MakeInkTarget(308, -62), MakeInkTarget(259, -128), MakeInkTarget(432, -132)};
            f.StartInkPractice(inkTargets, ManualRange ? null : ExampleSeed());
            if (!f.InkEnabled) throw new Exception("No ink range");
            Main.NewText("左键连射 · 右侧低靶为主目标，左上靶在范围内，右上靶在范围外", 166, 236, 255);
            Log("Ink range ready");
            if (ManualRange)
            {
                stage = 10;
                Main.OnPostDraw -= Run;
                return;
            }
            stage = 4;
            clock.Restart();
            return;
        }
        if (stage == 4 && t > .7)
        {
            stage = 5;
            shooting = true;
            ui = world = 0;
            clock.Restart();
            return;
        }
        if (stage != 5) return;
        if (t > 10) throw new TimeoutException("Ink test stalled");
        if (!gotFlight && f.InkFlightAge >= 6 && f.InkDirect == 2)
        {
            gotFlight = true; Capture("flight");
        }
        if (!gotBurst && f.InkHeavyAge >= 4 && !f.InkHeavyCrit)
        {
            gotBurst = true; Capture("impact");
        }
        if (!gotArea && f.InkHeavyAge >= 12 && !f.InkHeavyCrit)
        {
            gotArea = true; Capture("area");
            Log($"first volley loss={DummyLife-inkTargets[0].life}/{DummyLife-inkTargets[1].life}/{DummyLife-inkTargets[2].life}");
        }
        if (!gotCrit && f.InkHeavyCrit && f.InkHeavyAge >= 5)
        {
            gotCrit = true; Capture("critical");
        }
        if (sentFirstG && f.PracticeStage == "Ready")
        {
            if (recognitionAt < 0) recognitionAt = t;
            if (!inkRepeated && t - recognitionAt > .42) inkRepeated = pending = true;
        }
        if (inkRepeated && f.PracticeStage == "Idle" && t - recognitionAt > 1.95)
        {
            shooting = Main.mouseLeft = false;
            int primary = DummyLife - inkTargets[0].life, nearby = DummyLife - inkTargets[1].life;
            int outside = DummyLife - inkTargets[2].life;
            Log($"ink shots={f.InkShots} hits={f.InkDirect} splash={f.InkSplash} crits={f.InkCrits} loss={primary}/{nearby}/{outside} world={world} ui={ui}");
            if (f.InkShots != 7 || f.InkDirect != 7 || f.InkSplash != 2 || f.InkCrits != 1 ||
                primary != 110 || nearby != 30 || outside != 0 || Math.Abs(ui - world) > 1)
                throw new Exception("Ink damage, input or speed mismatch");
            foreach (var n in inkTargets) n.active = false;
            f.StopInkPractice();
            Log("PASS ink");
            stage = 10;
            WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
        }
    }
}
