using System;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

public sealed partial class TestSession
{
    private bool blueStarted, blueStopped, blueClose;
    private int blueWorld, blueUI, left, right, after4;
    private float startX, minX, maxX, stopX, near;
    private double blueRecognitionSpeed, running, stopTime;

    private void BlueCheck()
    {
        var focus = ModContent.GetInstance<FocusSystem>();
        double t = clock.Elapsed.TotalSeconds;
        if (stage == 4 && Main.instance.IsActive && t > .5)
        {
            Main.LocalPlayer.direction = 1;
            target.Center = Main.LocalPlayer.MountedCenter + new Vector2(246, -98);
            target.velocity = Vector2.Zero;
            Log($"Starting blue round={++attempt}");
            stage = 5;
            prior = "";
            pending = true;
            sentRepeat = blueStarted = blueStopped = blueClose = false;
            near = float.MaxValue;
            left = right = after4 = world = ui = 0;
            running = blueRecognitionSpeed = stopTime = 0;
            clock.Restart();
            return;
        }
        if (stage == 5)
        {
            if (t > 15) throw new TimeoutException("Stuck blue practice");
            string state = focus.PracticeStage;
            if (prior != state)
            {
                Log($"round={attempt} t={t:F3} state={state} shots={focus.PracticeShots} world={world} ui={ui} target={target.Center} center={focus.PracticeCenter}");
                prior = state;
            }
            if (state == "Charging" && t > .85 && !charged)
            {
                charged = true;
                Capture("charge");
            }
            if (state == "Controlling")
            {
                if (focus.Active) throw new Exception("Focus persisted into steering");
                Vector2 c = focus.PracticeCenter;
                if (!blueStarted)
                {
                    blueStarted = true;
                    startX = minX = maxX = c.X;
                    blueRecognitionSpeed = world / (double)Math.Max(1, ui);
                    blueWorld = world;
                    blueUI = ui;
                }
                minX = Math.Min(minX, c.X);
                maxX = Math.Max(maxX, c.X);
                stopX = c.X;
                near = Math.Min(near, Vector2.Distance(target.Center, c));
                float axis = focus.PracticeAxis;
                if (axis < 0) left = 1;
                if (axis > 0) right = 1;
                if (axis != 0 && t > 4) after4 = 1;
                if (attempt == 1 && !flying && focus.BlueTicks >= 32 && focus.BlueTicks % 12 >= 6)
                {
                    flying = true;
                    Capture("caught");
                }
                if (attempt <= 3 && !burst && t > 4.25 && Math.Abs(axis) >= .16f)
                {
                    burst = true;
                    Capture("move");
                }
                if (attempt == 4 && !sentRepeat && t >= 2.45)
                    pending = sentRepeat = true;
            }
            else if (blueStarted && !blueStopped)
            {
                blueStopped = true;
                running = (world - blueWorld) / (double)Math.Max(1, ui - blueUI);
                stopTime = t;
            }
            if (focus.BlueClosing)
            {
                blueClose = true;
                if (focus.PracticeCenter.X != stopX) throw new Exception("Moved while closing");
                if (attempt == 1 && ++afterHit == 4) Capture("close");
            }
            if (t > .25 && state == "Idle" && focus.PracticeEnergy == 1f)
            {
                Log($"blueEnd={attempt} shots={focus.PracticeShots} active={focus.Active} life={target.life}/{health} recognition={blueRecognitionSpeed:F2} speed={running:F2} start={startX:F1} min={minX:F1} max={maxX:F1} end={stopX:F1} left={left} right={right} after4={after4} pulses={focus.BluePulses} near={near:F1} close={(blueClose ? 1 : 0)} stop={stopTime:F2} energy={focus.PracticeEnergy:F2}");
                stage = 6;
                world = ui = 0;
                clock.Restart();
            }
        }
        else if (stage == 6 && t > .55)
        {
            Log($"normal={attempt} world={world} ui={ui}");
            if (attempt == 5)
            {
                focus.ToggleBluePractice();
                Log($"Finished blue practice={focus.PracticeEnabled} active={focus.Active}");
                stage = 10;
                target.active = false;
                WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
            }
            else stage = 4;
            clock.Restart();
        }
    }
}
