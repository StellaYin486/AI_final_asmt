using System;
using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.DataStructures;
using Terraria.GameContent;
using Terraria.ID;
using Terraria.Localization;
using Terraria.ModLoader;
using Vec = System.Numerics.Vector2;

namespace FocusProbe;

// Only the isolated bench calls StartGuardPractice. The battle command also
// grants passive protection. Scripted breakthrough attacks use Player.Hurt.
public sealed class GuardPracticePlayer : ModPlayer
{
    private bool Protected => !Main.dedServ && Player.whoAmI == Main.myPlayer &&
        (ModContent.GetInstance<FocusSystem>().GuardEnabled || ModContent.GetInstance<FocusSystem>().BattleActive);
    public override bool PreKill(double damage,int hitDirection,bool pvp,ref bool playSound,
        ref bool genDust,ref PlayerDeathReason damageSource)
    {
        if (Main.dedServ || pvp || !ModContent.GetInstance<FocusSystem>().SparePlayer(Player))return true;
        playSound=false; genDust=false;
        return false;
    }
    public override bool CanBeHitByNPC(NPC npc, ref int cooldownSlot) => !Protected;
    public override bool CanBeHitByProjectile(Projectile proj) => !Protected || !proj.hostile || proj.friendly;
}

public sealed partial class FocusSystem
{
    private GuardRange guard;
    public bool GuardEnabled => guard != null && PracticeEnabled && InWorld;
    public int GuardBlocks => guard?.Blocks ?? 0;
    public int GuardContacts => guard?.Contacts ?? 0;
    public bool GuardLocked => guard?.Warning is { Locked: true, Finished: false };
    public int GuardWarning => guard?.Warning is { Finished: false } w ? w.Age : -1;
    public int GuardHits => guard?.Hits ?? 0;
    public int GuardMisses => guard?.Misses ?? 0;
    public int GuardInterrupts => guard?.Interrupts ?? 0;
    public int GuardFxAge => guard?.FxAge ?? -1;
    public bool GuardFrozen => guard?.Frozen == true;
    public int GuardHitBlocks => guard?.HitBlocks ?? 0;

    public void StartGuardPractice(NPC[] targets)
    {
        if (!InWorld || PracticeEnabled || targets?.Length != 3) return;
        ResetFocus();
        practiceSkill = PracticeSkill.Void;
        PracticeEnabled = true;
        ink = new InkRange((NPC[])targets.Clone(), null);
        guard = new GuardRange(targets[0]);
    }

    public void StopGuardPractice()
    {
        if (guard != null) EndPractice();
    }

    public override void PostUpdatePlayers()
    {
        if (MeleeMode) melee.AfterPlayer();
        TrackMotion();
        if (GuardEnabled) guard.Step(this);
        if (DuelActive) duel.Step();
    }

    private sealed class GuardRange
    {
        private const float Radius = 38f, BodyRange = 48f;
        private readonly NPC attacker;
        private readonly List<Shot> incoming = new();
        private readonly List<(Vector2 normal, int born, int seed)> glints = new();
        private int tick, cycle, touchAge, sequence;
        private Vector2 contactNormal, hurtCenter;
        private float impactX;
        private bool hurt, broken;
        internal int Blocks, Contacts, Hits, Misses, Interrupts, HitBlocks;
        internal int FxAge = -1;
        internal WarnedStrike Warning;
        internal bool Frozen;

        private sealed class Shot
        {
            internal Projectile arrow;
            internal int identity;
            internal Vector2 previous, velocity;
            internal bool Alive => arrow.active && arrow.identity == identity &&
                Main.projectile[arrow.whoAmI] == arrow && Eligible(arrow);
        }

        internal GuardRange(NPC npc)
        {
            attacker = npc;
            attacker.noTileCollide = true;
        }

        private void Fire(Vector2 center, Vector2 offset, float speed)
        {
            Vector2 v = -Vector2.Normalize(offset) * speed;
            var p = Projectile.NewProjectileDirect(new EntitySource_Misc("GuardPractice"),
                center + offset, v, ProjectileID.WoodenArrowHostile, 14, 0f, Main.myPlayer);
            if (!p.active || p.whoAmI >= Main.maxProjectiles) return;
            p.aiStyle = -1;
            p.hostile = true;
            p.friendly = p.tileCollide = false;
            p.timeLeft = 115;
            p.rotation = v.ToRotation() + MathHelper.PiOver2;
            incoming.Add(new Shot { arrow = p, identity = p.identity, previous = offset, velocity = v });
        }

        private void Sweep(FocusSystem owner, Vector2 center)
        {
            for (int i = incoming.Count - 1; i >= 0; i--)
            {
                var shot = incoming[i];
                if (!shot.Alive) { incoming.RemoveAt(i); continue; }
                var p = shot.arrow;
                if (owner.VoidHeld(p)) continue;
                Vector2 relative = p.Center - center;
                // Slow the last part of the approach only. Missed arrows keep
                // moving away. Sweep player motion and this tick's arrow motion.
                float scale = Vector2.Dot(relative, shot.velocity) < 0 && shot.velocity.LengthSquared() < 400
                    ? Math.Clamp((relative.Length() - Radius) / 60f, .10f, 1f) : 1f;
                p.velocity = shot.velocity * scale;
                Vec prev = new(shot.previous.X, shot.previous.Y), now = new(relative.X, relative.Y);
                Vector2 future = relative + p.velocity;
                if (GuardGeometry.TryBlock(prev, now, Radius, out var point) ||
                    GuardGeometry.TryBlock(now, new Vec(future.X, future.Y), Radius, out point))
                {
                    p.active = false; // No Kill callback, secondary explosion or child projectiles.
                    incoming.RemoveAt(i);
                    glints.Add((Xna(point).SafeNormalize(-Vector2.UnitX), tick, ++Blocks));
                }
                else shot.previous = relative;
            }
        }

        private void Approach(Vector2 center)
        {
            if (!attacker.active || attacker.type != NPCID.BlueSlime || attacker.friendly ||
                Main.npc[attacker.whoAmI] != attacker) { touchAge = 0; return; }
            var offset = attacker.Center - center;
            var normal = offset.SafeNormalize(Vector2.UnitX);
            float distance = Math.Max(BodyRange, offset.Length() - 2.6f);
            if (distance <= BodyRange)
            {
                // Keep normal separation. Only the tangential component moves.
                float angle = -.45f + .37f * MathF.Sin(tick * .038f);
                if (normal.X < 0) angle = MathF.PI - angle;
                normal = normal.RotatedBy(Math.Clamp(MathHelper.WrapAngle(angle - normal.ToRotation()), -.036f, .036f));
                Contacts++;
                touchAge++;
            }
            else touchAge = 0;
            contactNormal = normal;
            attacker.velocity = Vector2.Zero;
            attacker.Center = center + normal * distance;
            attacker.timeLeft = 9999;
        }

        internal void Step(FocusSystem owner)
        {
            var player = Main.LocalPlayer;
            Vector2 center = player.Center;
            tick++;
            if (FxAge >= 0 && ++FxAge > 23) FxAge = -1;
            while (glints.Count > 0 && tick - glints[0].born >= 30) glints.RemoveAt(0);
            Frozen = owner.VoidHeld(attacker);
            if (!Frozen)
            {
                Approach(center);
                cycle++;
                // Keep the disposable drill playable without respawning.
                if (cycle == 60 && player.statLife <= 25) player.statLife = player.statLifeMax2;
                if (cycle % 19 == 1)
                {
                    int i = sequence++;
                    Fire(center, new Vector2(i % 3 == 2 ? 279 : -296, -23 - i % 4 * 64), 9f);
                    if (i % 3 == 0) Fire(center, new Vector2(-232, -245), 9f);
                }
                if (cycle >= 120 && Warning == null) Warning = new WarnedStrike();
            }
            bool intersects = Warning?.Step(center.X, player.width * .5f, Frozen) == true;
            bool impact = Warning is { Finished: true };
            int prior = Blocks;
            // A second, ordinary round deliberately crosses the player in
            // the very update that a special strike resolves.
            if (impact) Fire(center, new Vector2(-104, -22), 155f);
            Sweep(owner, center);
            if (!impact) return;
            impactX = Warning.CenterX;
            Warning = null;
            HitBlocks = Blocks - prior;
            hurtCenter = center;
            FxAge = 0;
            cycle = 30;
            hurt = broken = false;
            if (!intersects) { Misses++; return; }
            int before = player.statLife;
            player.Hurt(PlayerDeathReason.ByCustomReason(NetworkText.FromLiteral("FocusLab")), 16, 0);
            if (player.statLife >= before) return;
            hurt = true;
            Hits++;
            if (owner.trial.Busy)
            {
                owner.CancelPractice();
                Interrupts++;
                broken = true;
            }
        }

        internal void Draw()
        {
            Vector2 center = Main.LocalPlayer.Center - Main.screenPosition;
            if (touchAge > 0 && !Frozen) GuardVisuals.Contact(center, contactNormal, Radius, touchAge);
            foreach (var g in glints) GuardVisuals.Block(center, g.normal, Radius, tick - g.born, g.seed);
            if (Warning != null)
                GuardVisuals.Warning(Warning.CenterX - Main.screenPosition.X, WarnedStrike.HalfWidth, Warning.Age, WarnedStrike.TrackTicks, WarnedStrike.LockTicks, Frozen);
            else if (FxAge >= 0)
                GuardVisuals.Strike(impactX - Main.screenPosition.X, WarnedStrike.HalfWidth, FxAge, hurtCenter - Main.screenPosition, hurt);
        }

        internal void DrawHint(string status)
        {
            // Leave the centre free for the strike and the upper right for the cut-in.
            bool show = Warning != null || FxAge >= 0;
            string hint = !show ? "" : Label(Warning == null
                ? (broken ? "GuardBreak" : hurt ? "GuardHurt" : "GuardMiss")
                : Frozen ? "GuardHeld" : Warning.Locked ? "GuardDodge" : "GuardFollow");
            var font = FontAssets.MouseText.Value;
            float widest = Math.Max(font.MeasureString(status).X, font.MeasureString(hint).X);
            float scale = Math.Min(.88f, (Main.screenWidth * .44f - 46f) / Math.Max(1, widest));
            int w = (int)MathF.Ceiling(widest * scale) + 30, h = show ? 59 : 33;
            Color signal = !show || Frozen ? new Color(151, 241, 255) : new Color(255, 216, 109);
            var pixel = TextureAssets.MagicPixel.Value;
            var batch = Main.spriteBatch;
            batch.Draw(pixel, new Rectangle(21, 76, w, h), new Color(10, 19, 38) * .79f);
            batch.Draw(pixel, new Rectangle(21, 76, 3, h), signal);
            Utils.DrawBorderString(batch, status, new Vector2(35, 83), Color.White, scale);
            if (show) Utils.DrawBorderString(batch, hint, new Vector2(35, 109), signal, scale);
        }

        internal void Clear()
        {
            foreach (var s in incoming) if (s.Alive) s.arrow.active = false;
            incoming.Clear();
            glints.Clear();
        }
    }
}
