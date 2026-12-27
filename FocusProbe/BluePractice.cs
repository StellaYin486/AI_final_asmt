using System;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ID;
using Terraria.Localization;
using Terraria.ModLoader;

namespace FocusProbe;

public sealed class BlueTestCommand : ModCommand
{
    public override CommandType Type => CommandType.Chat;
    public override string Command => "bluetest";
    public override string Usage => "/bluetest";
    public override string Description => Language.GetTextValue("Mods.FocusProbe.BlueCommand");
    public override void Action(CommandCaller caller, string input, string[] args)
    {
        if (Main.netMode == NetmodeID.SinglePlayer && !Main.gameMenu)
            ModContent.GetInstance<FocusSystem>().ToggleBluePractice();
    }
}

// No persistent NPC flags. The instant the field ends the original AI and
// contact rules apply again, even while the closing effect is still visible.
public sealed class BluePracticeTarget : GlobalNPC
{
    private static bool Held(NPC npc) => !Main.dedServ && Main.netMode == NetmodeID.SinglePlayer &&
        ModContent.GetInstance<FocusSystem>().IsCaught(npc);
    public override bool PreAI(NPC npc) => !Held(npc);
    public override bool CanHitPlayer(NPC npc, Player target, ref int cooldownSlot) =>
        !Held(npc) && (Main.dedServ || !ModContent.GetInstance<FocusSystem>().VoidHeld(npc));
}

public sealed partial class FocusSystem
{
    private const float PulseDistance = 10f;
    private const int PulsePeriod = 12;
    public int BluePulses { get; private set; }
    public float PracticeAxis => trial.Blue?.Axis(Now) ?? 0f;
    public bool BlueClosing => trial.Blue?.Launched == true && !trial.Blue.Active;
    public int BlueTicks => trial.Blue?.Ticks ?? -1;

    internal bool IsCaught(NPC npc) => PracticeEnabled && trial.Blue?.Active == true &&
        (BattleActive ? CanHurt(npc) && !HeavyBody(npc) : npc.active && npc.type==NPCID.BlueSlime && !npc.friendly && !npc.boss)
        && !VoidHeld(npc) &&
        Vector2.DistanceSquared(npc.Center, PracticeCenter) <= BlueControl.Radius * BlueControl.Radius &&
        Collision.CanHitLine(npc.position, npc.width, npc.height, PracticeCenter, 1, 1);

    public override void PostUpdateNPCs()
    {
        if (BattleActive) StepInfinityBodies();
        if (trial.Blue?.Active != true || !InWorld) return;
        var center = PracticeCenter;
        foreach (var npc in Main.ActiveNPCs)
        {
            if (!IsCaught(npc)) continue;
            Vector2 delta = center - npc.Center;
            if (delta.LengthSquared() > 64f) delta = Vector2.Normalize(delta) * 8f;
            Vector2 shift = Collision.TileCollision(npc.position, delta, npc.width, npc.height);
            if (!Collision.SolidCollision(npc.position + shift, npc.width, npc.height))
                npc.position += shift;
            npc.velocity = Vector2.Zero;
            if (trial.Blue.Ticks % PulsePeriod == 0 &&
                Vector2.DistanceSquared(center, npc.Center) <= PulseDistance * PulseDistance)
                ++BluePulses;
        }
        PulseBlue(trial.Blue);
    }

    private void DrawBlue(BlueControl ball)
    {
        Vector2 pos = Xna(ball.Center) - Main.screenPosition;
        if (!ball.Active)
        {
            BlueVisuals.Close(pos, ball.Closing / (float)BlueControl.CloseTicks);
            return;
        }
        BlueVisuals.Active(pos, ball.Ticks / 60f, PracticeAxis);
        if (!BattleActive) Captives(ball);
    }

    private void Captives(BlueControl ball)
    {
        foreach (var npc in Main.ActiveNPCs)
        {
            if (!IsCaught(npc) || Vector2.DistanceSquared(npc.Center, PracticeCenter) > PulseDistance * PulseDistance)
                continue;
            float flash = BattleActive ? (pulseFrame.TryGetValue(npc.whoAmI,out int hit) ? MathF.Max(0f,1f-(battleFrame-hit)/6f) : 0f)
                : MathF.Max(0f, 1f - ball.Ticks % PulsePeriod / 5f);
            if (BattleActive) DrawCaptured(npc,flash);
            else BlueVisuals.Target(npc.Center - Main.screenPosition, npc.Size, flash);
        }
    }
}
