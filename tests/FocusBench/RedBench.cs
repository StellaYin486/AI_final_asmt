using System;
using System.IO;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;
using Terraria.DataStructures;
using Terraria.ID;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

// Prevent the Guide shooting the zero-damage target independently of the test.
public sealed class QuietRange : GlobalNPC
{
    public override bool PreAI(NPC npc) => !npc.townNPC || !TestSession.ScriptedRange;
}

// Runs only in the TestSession harness, inside a separate local save tree.
// Input is routed through tML. Never move the OS pointer or send OS keystrokes.
public sealed partial class TestSession
{
    private bool ManualRange => mode is "red-range" or "purple-range" or "blue-range" or "void-range"
        or "ink-range" or "guard-range" or "melee-range" or "gesture-range";
    internal static bool ScriptedRange => IsTest && Environment.GetEnvironmentVariable("FOCUS_TEST_KIND")
        is "red-test" or "red-range" or "purple-test" or "purple-range" or "blue-test" or "blue-range"
            or "void-test" or "void-range" or "ink-test" or "ink-range" or "guard-test" or "guard-range"
            or "melee-test" or "melee-range" or "gesture-test" or "gesture-range";
    private NPC target;
    private int health;
    private bool charged, flying, burst;
    private int afterHit;
    private string prior;

    private void AimAtTarget()
    {
        if (target == null || stage < 4 || stage > 6) return;
        // Change aim during the first charge, then move it away after release.
        Vector2 point = attempt == 2 && mode == "red-test" ? Main.LocalPlayer.Center + new Vector2(-84, 208)
            : target.Center;
        if (mode == "purple-test" && attempt == 3) point = Main.LocalPlayer.Center + new Vector2(-84, 208);
        if (stage == 5 && attempt == 1 && (clock.Elapsed.TotalSeconds < .6 || flying))
            point = Main.LocalPlayer.Center + new Vector2(-220, -40);
        Main.mouseX = (int)(point.X - Main.screenPosition.X);
        Main.mouseY = (int)(point.Y - Main.screenPosition.Y);
    }

    private void Capture(string name) => Snapshot(name)();

    // Read the current frame now. PNG compression can be deferred until
    // after the last time-sensitive input, still on the graphics thread.
    private Action Snapshot(string name)
    {
        var gpu = Main.instance.GraphicsDevice;
        int w = gpu.PresentationParameters.BackBufferWidth, h = gpu.PresentationParameters.BackBufferHeight;
        var pixels = new Color[w*h];
        gpu.GetBackBufferData(pixels);
        for (int i = 0; i < pixels.Length; ++i) pixels[i].A = 255;
        return () =>
        {
            using var image = new Texture2D(gpu, w, h);
            image.SetData(pixels);
            using var stream = File.Create(Path.Combine(Main.SavePath, name + ".png"));
            image.SaveAsPng(stream, w, h);
            Log("Captured " + name);
        };
    }

    private void RedCheck()
    {
        var focus = ModContent.GetInstance<FocusSystem>();
        double t = clock.Elapsed.TotalSeconds;
        if (stage == 3 && Main.instance.IsActive && t > 1.5)
        {
            if (mode.StartsWith("void")) focus.ToggleVoidPractice();
            else if (mode.StartsWith("blue"))
            {
                focus.ToggleBluePractice();
                Main.LocalPlayer.direction = 1;
            }
            else focus.TogglePractice(mode is "purple-test" or "purple-range");
            Vector2 p = Main.LocalPlayer.MountedCenter + new Vector2(246, -98);
            target = NPC.NewNPCDirect(new EntitySource_Misc("FocusBench"), p, NPCID.BlueSlime);
            target.Center = p;
            target.aiStyle = -1;
            target.noGravity = true;
            target.velocity = Vector2.Zero;
            target.timeLeft = 6000;
            health = target.life;
            string spell = mode.StartsWith("void") ? "Void" : mode.StartsWith("blue") ? "Blue" :
                mode.StartsWith("purple") ? "Purple" : "Red";
            Log($"{spell} practice={focus.PracticeEnabled} target={p} health={health}");
            if (ManualRange)
            {
                // The interactive range never feeds input or captures screenshots.
                stage = 10;
                Main.OnPostDraw -= Run;
                return;
            }
            stage = 4;
            clock.Restart();
        }
        else if (stage == 4 && Main.instance.IsActive && t > .5)
        {
            Log($"Starting red round={++attempt}");
            pending = true;
            stage = 5;
            prior = "";
            ui = world = 0;
            clock.Restart();
        }
        else if (stage == 5)
        {
            string state = focus.PracticeStage + "/" + focus.PracticeHit;
            if (state != prior)
            {
                Log($"round={attempt} t={t:F3} state={state} energy={focus.PracticeEnergy:F2} shots={focus.PracticeShots} impacts={focus.PracticeImpacts} world={world} ui={ui} inputAim={focus.PracticeAim} point={focus.PracticeCenter}");
                prior = state;
            }
            if (attempt == 1)
            {
                if (!charged && t > 1.64 && focus.PracticeStage == "Charging")
                {
                    charged = true;
                    Capture("charge");
                }
                if (!flying && focus.PracticeHit == "None" &&
                    Vector2.Distance(focus.PracticeCenter, Main.LocalPlayer.Center) >= 90)
                {
                    flying = true;
                    Capture("flight");
                }
                if (!burst && focus.PracticeHit == "Enemy" && ++afterHit >= 5)
                {
                    burst = true;
                    Capture("impact");
                }
            }
            if (attempt == 3 && !sentRepeat && t > .7)
                pending = sentRepeat = true;
            if (t > 9) throw new TimeoutException("Stuck red practice");
            if (t >= .25 && focus.PracticeStage == "Idle" && focus.PracticeHit == "Idle" && focus.PracticeEnergy == 1f)
            {
                Log($"redEnd={attempt} shots={focus.PracticeShots} impacts={focus.PracticeImpacts} active={focus.Active} life={target.life}/{health}");
                stage = 6;
                world = ui = 0;
                clock.Restart();
            }
        }
        else if (stage == 6 && t >= .55)
        {
            Log($"normal={attempt} world={world} ui={ui}");
            if (attempt == 5)
            {
                focus.TogglePractice();
                Log($"Finished red practice={focus.PracticeEnabled} active={focus.Active}");
                stage = 10;
                target.active = false;
                WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
            }
            else stage = 4;
            clock.Restart();
        }
    }
}
