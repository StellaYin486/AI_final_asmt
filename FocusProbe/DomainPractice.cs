using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ID;
using Terraria.Localization;
using Terraria.ModLoader;
using Vec = System.Numerics.Vector2;

namespace FocusProbe;

public sealed class VoidTestCommand : ModCommand
{
    public override CommandType Type => CommandType.Chat;
    public override string Command => "voidtest";
    public override string Usage => "/voidtest";
    public override string Description => Language.GetTextValue("Mods.FocusProbe.VoidCommand");
    public override void Action(CommandCaller caller, string input, string[] args)
    {
        if (Main.netMode == NetmodeID.SinglePlayer && !Main.gameMenu)
            ModContent.GetInstance<FocusSystem>().ToggleVoidPractice();
    }
}

public sealed partial class FocusSystem
{
    private readonly List<(DomainField Field, Vector2 Point)> fragments = new();
    public int VoidTicks => trial.LatestDomain?.Ticks ?? -1;
    public int VoidShattered => fragments.Count;
    public void ToggleVoidPractice() => SetRange(PracticeSkill.Void);
    private bool Inside(Vector2 center) => InWorld && trial.FrozenAt(new Vec(center.X, center.Y));
    public bool VoidHeld(NPC npc) => PracticeEnabled && (BattleActive ? Hostile(npc) :
        npc.active && npc.type==NPCID.BlueSlime && !npc.boss && !npc.friendly) && Inside(npc.Center);
    private static bool Eligible(Projectile p) => p.active && p.hostile && !p.friendly && p.type==ProjectileID.WoodenArrowHostile;
    private bool CanFreeze(Projectile p) => BattleActive ? p.active && p.hostile && !p.friendly : Eligible(p);
    public bool VoidHeld(Projectile projectile) => CanFreeze(projectile) && Inside(projectile.Center);

    // Live fields cover all hostiles, including bosses. Skip the whole simulation
    // step, including collision, gravity, lifetime and extra projectile updates.
    // No NPC state needs restoring, and friendly attacks keep running.
    private void UpdateTarget(On_NPC.orig_UpdateNPC orig, NPC npc, int i)
    {
        if (trial.Effects.Count == 0 || !VoidHeld(npc)) orig(npc, i);
    }

    private void UpdateArrow(On_Projectile.orig_Update orig, Projectile projectile, int i)
    {
        if (trial.Effects.Count!=0 && VoidHeld(projectile))return;
        if (BattleActive)
        {
            if(Breakthrough(projectile)){ if(duel.HoldArrow)return; }
            else if(Intercept(projectile))return;
        }
        orig(projectile,i);
    }

    private void ClearArrows(DomainField domain)
    {
        // The field cannot move or contract before the end of freeze. Only
        // arrows in this final disk can be held. Skip Kill and its side effects.
        foreach (var arrow in Main.ActiveProjectiles)
        {
            if (!CanFreeze(arrow) || (domain.Freezing ? !domain.Covers(new Vec(arrow.Center.X, arrow.Center.Y)) :
                Vector2.DistanceSquared(arrow.Center, Xna(domain.Center)) > domain.Radius * domain.Radius))
                continue;
            // During an extension an older boundary must not shatter projectiles
            // that are still suspended by the newer domain.
            if (!domain.Freezing && Inside(arrow.Center))continue;
            if (fragments.Count<192) fragments.Add((domain, arrow.Center));
            arrow.active = false;
        }
    }

    private void DrawDomain(DomainField field)
    {
        if(!BattleActive) DomainVisuals.Field(Xna(field.Center) - Main.screenPosition, field.Radius, field.Seconds);
        if (field.Freezing)
        {
            foreach (var npc in Main.ActiveNPCs)
                if (VoidHeld(npc))
                    DomainVisuals.Frozen(npc.Center - Main.screenPosition, npc.Size, field.Seconds, false);
            foreach (var arrow in Main.ActiveProjectiles)
                if (VoidHeld(arrow))
                    DomainVisuals.Frozen(arrow.Center - Main.screenPosition, arrow.Size, field.Seconds, true);
        }
        foreach (var (owner, point) in fragments)
            DomainVisuals.Shatter(point - Main.screenPosition, (owner.Ticks - DomainField.FreezeTicks) / 60f);
    }
}
