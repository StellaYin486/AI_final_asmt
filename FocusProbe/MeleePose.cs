using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;
using Terraria.GameContent;
using Terraria.ModLoader;

namespace FocusProbe;

public sealed partial class FocusSystem
{
    private sealed partial class MeleeRange
    {
        // Use Terraria's own player and equipment. The two arms rotate independently
        // so the jab, cross, palm and falling punch survive a change of outfit.
        internal bool Pose(Player p)
        {
            RestorePose();
            int f = Seq.Frame;
            if (Seq.Phase is MeleePhase.Idle or MeleePhase.Window ||
                Seq.Phase is MeleePhase.Recovery or MeleePhase.Impact && f >= 36 ||
                Seq.Phase == MeleePhase.Finale && f >= 88) return false;
            float arm = -.55f, other = -.78f, tilt = 0;
            bool reach = true, cross = false;
            switch (Seq.Phase)
            {
                case MeleePhase.Basic when Seq.Step < 3:
                    float jab = Ease((f - 4f) / 2f) * (1 - Ease((f - 9f) / 4f));
                    arm = -.74f + .63f * jab;
                    tilt = -.05f + .23f * jab;
                    cross = Seq.Step == 2;
                    reach = jab > .44f;
                    break;
                case MeleePhase.Basic when Seq.Step == 3:
                    tilt = -.34f * Ease(f / 12f) * (1 - Ease((f - 20) / 9f));
                    reach = false;
                    break;
                case MeleePhase.Basic:
                    float raised = Ease(f / 17f);
                    arm = 1.45f * (1 - raised);
                    other = 1.35f;
                    tilt = .07f * raised;
                    cross = true;
                    break;
                case MeleePhase.Recovery:
                    float u = Ease((f - 4f) / 32f);
                    arm = 1.52f * u;
                    tilt = -.18f * (1 - u);
                    other = 1.38f;
                    cross = true;
                    break;
                case MeleePhase.Chase:
                    bool dive = Seq.Chain == 3;
                    float swing = Ease((f - (dive ? 26 : Seq.Chain == 0 ? 18 : 30)) / (dive ? 10f : 4f));
                    tilt = dive ? .28f + .88f * swing : .34f;
                    arm = dive ? -1.68f + 2.76f * swing : -.82f + .72f * swing;
                    reach = dive || swing > .4f;
                    break;
                case MeleePhase.Impact:
                    float back = Ease((f - 11f) / 25f);
                    tilt = .35f * (1 - back);
                    arm = -.08f + 1.53f * back;
                    other = -.5f + 1.89f * back;
                    break;
                case MeleePhase.Finale:
                    float fall = Ease((f - 29f) / 25f);
                    float rise = Ease((f - 60f) / 28f);
                    tilt = (1.13f - .59f * fall) * (1 - rise);
                    arm = 1.12f + .37f * rise;
                    other = 1.78f - 2.43f * fall + 2.1f * rise;
                    break;
            }
            p.ChangeDir(dir);
            p.fullRotationOrigin = p.Size * .5f;
            p.fullRotation = tilt * dir;
            posed = p;
            float angle = (arm - MathHelper.PiOver2 - tilt) * dir;
            float rest = (other - MathHelper.PiOver2 - tilt) * dir;
            var full = Player.CompositeArmStretchAmount.Full;
            var guard = Player.CompositeArmStretchAmount.Quarter;
            var extension = reach ? full : Player.CompositeArmStretchAmount.ThreeQuarters;
            p.SetCompositeArmFront(true, cross ? guard : extension, cross ? rest : angle);
            p.SetCompositeArmBack(true, cross ? extension : guard, cross ? angle : rest);
            return true;
        }

        private void Kick(Vector2 center)
        {
            int age = Seq.Frame;
            float knee = Ease(age / 10f) * (1 - Ease((age - 20f) / 10));
            float thrust = Ease((age - 12f) / 3) * (1 - Ease((age - 20f) / 5));
            Vector2 hip = center + Side(dir, 2, 5);
            Vector2 joint = hip + Side(dir, 5 + 9 * knee, 8 - 17 * knee);
            Vector2 boot = hip + Side(dir, 3 + 9 * knee + 18 * thrust, 13 - 9 * knee - 12 * thrust);
            void Limb(Vector2 a, Vector2 b, int width, Color color)
            {
                Vector2 l = b - a;
                // MagicPixel is a texture strip. Scaling the entire strip
                // stretches each shin and boot across the screen.
                Main.spriteBatch.Draw(TextureAssets.MagicPixel.Value, a, new Rectangle(0, 0, 1, 1), color, l.ToRotation(),
                    new Vector2(0, .5f), new Vector2(l.Length() + 1, width), SpriteEffects.None, 0f);
            }
            var pants = Main.LocalPlayer.pantsColor;
            Limb(hip, joint, 9, new Color(13,17,32));
            Limb(joint, boot, 8, new Color(13,17,32));
            Limb(hip, joint, 6, pants);
            Limb(joint, boot, 5, pants);
            Limb(boot - Side(dir, 0, 5), boot + Side(dir, 1, 5), 7, Main.LocalPlayer.shoeColor);
            Limb(boot + Side(dir, 4, -5), boot + Side(dir, 4, 5), 2, new Color(230,245,255));
        }

        internal void Draw()
        {
            if (!Enabled) return;
            Vector2 center = Main.LocalPlayer.Center - Main.screenPosition;
            if (Seq.Phase == MeleePhase.Basic)
            {
                if (Seq.Step == 3 && combat==null) Kick(center);
                if (Seq.Step == 4)
                {
                    float u = Ease(Seq.Frame / 17f);
                    MeleeVisuals.Charge(center + Side(dir, 6 + 15 * u, 13 - 17 * u), dir, Seq.Frame);
                }
            }
            if (Seq.Phase == MeleePhase.Window)
            {
                CueDraws++;
                MeleeVisuals.Cue(center, Seq.Frame / (float)Seq.WindowTicks, Seq.Chain + 1);
            }
            foreach (var spark in fx)
            {
                int age = tick - spark.Born;
                Vector2 pos = spark.Point - Main.screenPosition;
                if (spark.Type == Echo) MeleeVisuals.Echo(pos, spark.Direction, age);
                else if (spark.Type < 0) MeleeVisuals.Strike(pos, spark.Direction, -spark.Type, age);
                else MeleeVisuals.Flash(pos, spark.Direction, spark.Type, age);
            }
            if (EligibleEnemy(marked) && !(Seq.Phase == MeleePhase.Impact && Seq.Frame < 13))
            {
                float closing = Seq.Phase == MeleePhase.Chase ? Ease(Seq.Frame / 24f) : 0;
                MeleeVisuals.Mark(marked.Top - new Vector2(0, 22) - Main.screenPosition, closing);
            }
            // Show the beat in the player's line of sight. Only the active
            // window is blue. The small neutral bar does not accept a click.
            if (MeleeHintsEnabled && (Seq.Phase == MeleePhase.Window ||
                (Seq.Phase is MeleePhase.Recovery or MeleePhase.Impact && Seq.Frame >= 18)))
            {
                bool live = Seq.Phase == MeleePhase.Window;
                float ratio = live ? 1f - Seq.Frame / (float)Seq.WindowTicks :
                    (Seq.Frame - 18f) / (MeleeSequence.RecoveryTicks - 18f);
                MeleeVisuals.Beat(center, ratio, live, live ? Label("MeleeClick") : null);
            }
        }

        internal bool DrawFinisher()
        {
            int age = CutAge;
            if (age >= 0 && !Main.mapFullscreen && !Main.ingameOptionsWindow)
                MeleeVisuals.CutIn(dir, age);
            return true;
        }

        internal void DrawHint(ModKeybind toggle)
        {
            var keys = toggle.GetAssignedKeys();
            string binding = keys.Count > 0 ? keys[0] : Label("MeleeUnbound");
            bool blue = Seq.Phase == MeleePhase.Window;
            bool warning = Seq.Feedback != CueFeedback.None || Seq.EarlyPress;
            string message = !Enabled ? Label("MeleeInk") :
                Seq.EarlyPress ? Label("MeleeEarly") :
                warning ? Label("Melee" + Seq.Feedback) :
                Seq.Phase switch
                {
                    MeleePhase.Basic when Seq.Step == 4 => Label(Seq.ButtonDown ? "MeleeRelease" : "MeleeReleased"),
                    MeleePhase.Recovery => Label(Seq.ButtonDown ? "MeleeLetGo" : "MeleeWait"),
                    MeleePhase.Window => Label("MeleeNow") + $"  {Seq.Chain + 1}/4",
                    MeleePhase.Chase => Label("MeleeChase"),
                    MeleePhase.Finale => Label("MeleeFinish"),
                    MeleePhase.Impact => Label("MeleeImpact") + $"  {Seq.Chain}/4",
                    MeleePhase.Idle when misses > 0 => Label("MeleeMiss"),
                    MeleePhase.Idle when lastFlash == 4 && idle < 42 => Label("MeleeDone"),
                    _ => Label("MeleeStart")
                };
            string text = message + "   ·   " + binding + " " + Label("MeleeSwap");
            float scale = Math.Min(.9f, (Main.screenWidth * .56f - 30f) /
                Math.Max(1f, FontAssets.MouseText.Value.MeasureString(text).X));
            int width = 28 + (int)MathF.Ceiling(FontAssets.MouseText.Value.MeasureString(text).X * scale);
            int x = (Main.screenWidth - width) / 2;
            var batch = Main.spriteBatch;
            var pixel = TextureAssets.MagicPixel.Value;
            var color = blue ? new Color(110,240,255) : warning ? new Color(255,207,111) : Color.White;
            batch.Draw(pixel, new Rectangle(x, 76, width, 36), new Color(8,16,32) * .84f);
            if (blue) batch.Draw(pixel, new Rectangle(x, 109, width * (Seq.WindowTicks - Seq.Frame) / Seq.WindowTicks, 3), color);
            Utils.DrawBorderString(batch, text, new Vector2(Main.screenWidth * .5f, 82), color, scale, .5f);
        }
    }
}
