using System;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.DataStructures;
using Terraria.ID;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

// Exercise movement via the isolated test player's actual controls. Manual
// practice never supplies input. It only prepares a moving target and an arrow.
public sealed class DomainPlayer : ModPlayer
{
    public override void SetControls()
    {
        if (Player.whoAmI != Main.myPlayer) return;
        var mode = Environment.GetEnvironmentVariable("FOCUS_TEST_KIND");
        if (mode is not ("gesture-test" or "void-test") || !TestSession.ScriptedRange) return;
        if (mode=="gesture-test")
        {
            var focus=ModContent.GetInstance<FocusSystem>();
            int age=focus.BlueTicks;
            if (age is >=52 and <70)Player.controlRight=true;
            if (age is >=58 and <69)Player.controlJump=true;
            if (age is >=117 and <135)Player.controlLeft=true;
            return;
        }
        var tick = ModContent.GetInstance<FocusSystem>().VoidTicks;
        if (tick >= 66 && tick < 84) Player.controlRight = true;
        if (tick >= 102 && tick < 120) Player.controlLeft = true;
    }
}

public sealed partial class TestSession
{
    private Projectile arrow, friendly;
    private bool prepared;
    private Vector2 frozenEnemy, frozenArrow, fixedOrigin, playerStart, friendlyStart;
    private float drift, walked, friendlyTravel;
    private int freezeStart, freezeLast, frozenLife, shattered, resumed;
    private int startWorld, startUI;
    private double voidRecognitionSpeed, activeSpeed;
    private bool expandShot, closeShot;

    private static Projectile MakeArrow(bool hostile)
    {
        int type = hostile ? ProjectileID.WoodenArrowHostile : ProjectileID.WoodenArrowFriendly;
        var start = Main.LocalPlayer.Center + (hostile ? new Vector2(-212, -64) : new Vector2(8, -32));
        var proj = Projectile.NewProjectileDirect(new EntitySource_Misc("FocusBench"), start,
            new Vector2(hostile ? 1.1f : 3f, 0f), type, 0, 0f, Main.myPlayer);
        proj.aiStyle = -1;
        proj.hostile = hostile;
        proj.friendly = !hostile;
        proj.rotation = MathHelper.PiOver2;
        proj.tileCollide = false;
        proj.timeLeft = 350;
        proj.damage = 0;
        return proj;
    }

    public override void PreUpdateNPCs()
    {
        if (!ScriptedRange || !mode.StartsWith("void") || stage < 4 || target == null || !target.active) return;
        var focus = ModContent.GetInstance<FocusSystem>();
        if (!focus.PracticeEnabled) return;
        if (!prepared && focus.PracticeStage == "Charging")
        {
            prepared = true;
            target.Center = Main.LocalPlayer.Center + new Vector2(246, -98);
            target.velocity = new Vector2(-.55f, 0);
            arrow = MakeArrow(true);
        }
        if (focus.VoidTicks == 36 && !ManualRange)
        {
            friendly = MakeArrow(false);
            friendlyStart = friendly.Center;
        }
        if (prepared && focus.VoidTicks < 0 && focus.PracticeStage == "Idle")
        {
            target.velocity = Vector2.Zero;
            if (arrow != null && arrow.active && arrow.type == ProjectileID.WoodenArrowHostile) arrow.active = false;
            if (friendly != null && friendly.active && friendly.type == ProjectileID.WoodenArrowFriendly) friendly.active = false;
            prepared = false;
        }
    }

    private void VoidCheck()
    {
        var focus = ModContent.GetInstance<FocusSystem>();
        double t = clock.Elapsed.TotalSeconds;
        if (stage == 4 && Main.instance.IsActive && t > .5)
        {
            Log($"Starting void round={++attempt}");
            stage = 5;
            prior = "";
            pending = true;
            sentRepeat = false;
            freezeStart = freezeLast = -1;
            drift = walked = friendlyTravel = 0;
            voidRecognitionSpeed = activeSpeed = 0;
            world = ui = shattered = resumed = 0;
            arrow = friendly = null;
            clock.Restart();
            return;
        }
        if (stage == 5)
        {
            int tick = focus.VoidTicks;
            if (t > 11) throw new TimeoutException("Stuck domain");
            string state = tick < 0 ? focus.PracticeStage : tick < 240 ? "Open" : "Closing";
            if (state != prior)
            {
                Log($"round={attempt} t={t:F3} state={state} tick={tick} shots={focus.PracticeShots} world={world} ui={ui} target={target.Center} arrow={arrow?.Center}");
                prior = state;
            }
            if (attempt == 1 && t > 1.38 && state == "Charging" && !charged)
            {
                charged = true;
                Capture("charge");
            }
            if (attempt == 3 && !sentRepeat && t >= .9) pending = sentRepeat = true;

            if (tick >= 0)
            {
                if (focus.Active) throw new Exception("Focus persisted during domain");
                if (voidRecognitionSpeed == 0)
                {
                    startWorld = world;
                    startUI = ui;
                    voidRecognitionSpeed = world / (double)Math.Max(1, ui);
                    playerStart = Main.LocalPlayer.Center;
                    fixedOrigin = focus.PracticeCenter;
                }
                if (fixedOrigin != focus.PracticeCenter) throw new Exception("Field followed player");
                if (tick < 240 && focus.VoidHeld(target) && arrow != null && focus.VoidHeld(arrow))
                {
                    if (freezeStart < 0)
                    {
                        freezeStart = tick;
                        frozenEnemy = target.Center;
                        frozenArrow = arrow.Center;
                        frozenLife = arrow.timeLeft;
                        if (arrow.velocity.Length() == 0 || target.velocity.Length() == 0)
                            throw new Exception("Expected moving targets");
                    }
                    freezeLast = tick;
                    if (arrow.timeLeft != frozenLife) throw new Exception("Hostile arrow lifetime advanced");
                    drift = Math.Max(drift, Math.Max(Vector2.Distance(target.Center, frozenEnemy),
                        Vector2.Distance(arrow.Center, frozenArrow)));
                    walked = Math.Max(walked, Vector2.Distance(playerStart, Main.LocalPlayer.Center));
                    if (friendly?.active == true)
                        friendlyTravel = Math.Max(friendlyTravel, Vector2.Distance(friendlyStart, friendly.Center));
                }
                else if (tick >= 240)
                {
                    if (focus.VoidShattered == 1 && arrow?.active == false) shattered = 1;
                    if (Vector2.Distance(target.Center, frozenEnemy) >= 4f && !focus.VoidHeld(target)) resumed = 1;
                }
                else if (freezeStart >= 0) throw new Exception("Field released a target too early");

                if (attempt == 1)
                {
                    if (tick >= 3 && !expandShot) { expandShot = true; Capture("expand"); }
                    else if (tick >= 26 && !flying) { flying = true; Capture("open"); }
                    else if (tick >= 79 && !burst) { burst = true; Capture("hold"); }
                    else if (tick >= 255 && !closeShot) { closeShot = true; Capture("close"); }
                }
            }
            if (t > .25 && tick < 0 && state == "Idle" && focus.PracticeEnergy == 1f)
            {
                if (voidRecognitionSpeed == 0) voidRecognitionSpeed = world / (double)Math.Max(1, ui);
                else activeSpeed = (world-startWorld) / (double)Math.Max(1, ui-startUI);
                int frozen = freezeStart < 0 ? 0 : freezeLast - freezeStart + 1;
                Log($"voidEnd={attempt} shots={focus.PracticeShots} active={focus.Active} life={target.life}/{health} recognition={voidRecognitionSpeed:F2} speed={activeSpeed:F2} frozen={frozen} drift={drift:F2} bullet={(freezeStart >= 0 ? 1 : 0)} shattered={shattered} resumed={resumed} energy={focus.PracticeEnergy:F2} walked={walked:F1} friendlyTravel={friendlyTravel:F1}");
                if (frozen > 0 && (walked < 5 || friendlyTravel < 30)) throw new Exception("Player or friendly attacks paused");
                stage = 6;
                world = ui = 0;
                clock.Restart();
            }
        }
        else if (stage == 6 && t > .55)
        {
            Log($"normal={attempt} world={world} ui={ui}");
            if (attempt == 4)
            {
                focus.ToggleVoidPractice();
                Log($"Finished void practice={focus.PracticeEnabled} active={focus.Active}");
                stage = 10;
                target.active = false;
                WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
            }
            else stage = 4;
            clock.Restart();
        }
    }
}
