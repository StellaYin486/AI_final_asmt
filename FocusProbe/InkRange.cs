using System;
using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ID;
using Terraria.ModLoader;

namespace FocusProbe;

// Isolated drills use explicit targets. Only the opted-in battle mode
// supplies the world pool and its damage/eligibility policy.
public sealed partial class FocusSystem
{
    private InkRange ink;
    internal bool InkPosing => ink?.Posing == true && !trial.Busy;
    internal Vector2 InkAim => ink.Arm;
    public int InkShots => ink?.Shots ?? 0;
    public int InkDirect => ink?.Direct ?? 0;
    public int InkSplash => ink?.Splash ?? 0;
    public int InkCrits => ink?.Crits ?? 0;
    public int InkHeavyAge => ink?.HeavyAge ?? -1;
    public bool InkHeavyCrit => ink?.HeavyCrit == true;
    public int InkFlightAge => ink?.FlightAge ?? -1;
    public bool InkEnabled => ink != null;

    public void StartInkPractice(NPC[] targets, int? seed = null)
    {
        if (!InWorld || PracticeEnabled || targets == null || targets.Length != 3) return;
        ResetFocus();
        practiceSkill = PracticeSkill.Red; // Only the READY/timeout part of the replay protocol is used.
        PracticeEnabled = true;
        ink = new InkRange((NPC[])targets.Clone(), seed);
    }

    public void StopInkPractice()
    {
        if (InkEnabled) EndPractice();
    }
}

public sealed class InkPracticePlayer : ModPlayer
{
    public override void SetControls()
    {
        if (!Main.dedServ && Player.whoAmI == Main.myPlayer &&
            ModContent.GetInstance<FocusSystem>().InkEnabled)
            Player.controlUseItem = false;
    }
}

internal sealed class InkRange
{
    private const int Range = 900, Speed = 27, Radius = 92;
    private readonly NPC[] targets;
    private readonly Random rolls;
    private readonly FocusSystem combat;
    private readonly List<Bolt> shots = new();
    private int tick, next, segment, last = -100;
    private bool waitForRelease;
    internal int Shots { get; private set; }
    internal int Direct { get; private set; }
    internal int Splash { get; private set; }
    internal int Crits { get; private set; }
    internal int HeavyAge { get; private set; } = -1;
    internal bool HeavyCrit { get; private set; }
    internal int FlightAge { get; private set; } = -1;
    internal bool Posing => tick - last < 18;
    internal Vector2 Arm { get; private set; } = Vector2.UnitX;

    internal InkRange(NPC[] selected, int? seed, FocusSystem owner=null)
    {
        targets = selected;
        combat=owner;
        rolls = seed.HasValue ? new Random(seed.Value) : new Random();
    }

    private sealed class Bolt
    {
        internal Vector2 start, pos, dir;
        internal bool heavy, critical;
        internal int age, traveled, id, hitAge = -1;
    }

    internal void Interrupt()
    {
        waitForRelease = true;
        last = -100;
        segment = 0;
        next = tick;
    }

    internal void Update(Vector2 origin, Vector2 aim, bool locked)
    {
        tick++;
        if (HeavyAge >= 0) HeavyAge++;
        if (FlightAge >= 0) FlightAge++;
        var player = Main.LocalPlayer;
        bool down = Main.mouseLeft;
        if (locked || Main.playerInventory || player.mouseInterface || player.mount.Active)
            Interrupt();
        else if (!down)
            waitForRelease = false;
        else if (!waitForRelease && tick >= next)
        {
            if (tick - last >= 48) segment = 0;
            bool heavy = segment == 2;
            shots.Add(new Bolt { start = origin + aim * 21f, pos = origin, dir = aim,
                heavy = heavy, critical = rolls.Next(100) < 20, id = ++Shots });
            combat?.BasicBeat(origin,aim,0,heavy);
            last = tick;
            next = tick + (heavy ? 27 : segment == 0 ? 9 : 12);
            segment = (segment + 1) % 3;
            if (heavy) FlightAge = 0;
        }
        if (Posing)
        {
            Arm = aim.RotatedBy(-Math.Sign(aim.X) * .074f * Math.Max(0, 1 - (tick - last) / 5f));
            player.ChangeDir(aim.X < 0f ? -1 : 1);
        }
        // Only new shots depend on input. Already airborne bolts keep their
        // original vector and travel at normal world speed during recognition.
        for (int i = shots.Count - 1; i >= 0; --i)
        {
            var shot = shots[i];
            shot.age++;
            if (shot.hitAge >= 0)
            {
                if (++shot.hitAge >= (shot.heavy ? 20 : 11)) shots.RemoveAt(i);
                continue;
            }
            int end = Math.Min(Range, shot.traveled + Speed + (shot.age == 1 ? 21 : 0));
            while (shot.traveled < end)
            {
                int step = Math.Min(2, end - shot.traveled);
                shot.traveled += step;
                shot.pos += shot.dir * step;
                if (Collision.SolidCollision(shot.pos - new Vector2(2f), 4, 4))
                {
                    // Walls get an ink splash only. The damaging ring requires a target.
                    shot.heavy = shot.critical = false;
                    shot.hitAge = 0;
                    break;
                }
                foreach (var enemy in targets)
                {
                    if (!Valid(enemy) || !Touches(enemy, shot.pos, shot.heavy ? 6 : 3)) continue;
                    Resolve(shot, enemy);
                    break;
                }
                if (shot.hitAge >= 0) break;
            }
            if (shot.traveled >= Range && shot.hitAge < 0) shots.RemoveAt(i);
        }
    }

    private bool Valid(NPC n) => combat!=null ? FocusSystem.CanHurt(n) : n != null && n.active && n.life > 0 &&
        n.type == NPCID.BlueSlime && !n.friendly && ReferenceEquals(Main.npc[n.whoAmI], n);

    private static bool Touches(NPC n, Vector2 p, float radius)
    {
        var closest = Vector2.Clamp(p, n.position, n.position + n.Size);
        return Vector2.DistanceSquared(p, closest) <= radius * radius;
    }

    private void Resolve(Bolt shot, NPC primary)
    {
        shot.hitAge = 0;
        Direct++;
        if (shot.critical) Crits++;
        combat?.BasicBeat(shot.pos,shot.dir,-1,shot.heavy || shot.critical);
        if (shot.heavy) { HeavyAge = 0; HeavyCrit = shot.critical; }
        foreach (var n in targets)
        {
            bool direct = n == primary;
            if (!Valid(n) || (!direct && (!shot.heavy || !Touches(n, shot.pos, Radius)
                || !Collision.CanHitLine(shot.pos, 1, 1, n.position, n.width, n.height)))) continue;
            if (!direct) Splash++;
            if (combat!=null)
            {
                combat.Damage(n,direct && shot.heavy ? 680 : 295,shot.dir,shot.critical);
                continue;
            }
            int damage = direct && shot.heavy ? 20 : 10;
            if (shot.critical) damage *= 2;
            n.StrikeNPC(new NPC.HitInfo { Damage = damage, Crit = shot.critical,
                HitDirection = shot.dir.X < 0 ? -1 : 1, Knockback = 0f, DamageType = DamageClass.Generic });
            // Keep the range usable across many rounds without killing a dummy.
            if (n.active && n.life < 100) n.life = n.lifeMax;
        }
    }

    internal void Draw()
    {
        foreach (var shot in shots)
        {
            if (shot.age <= 6)
                InkVisuals.Flash(shot.start - Main.screenPosition, shot.dir, (shot.age - 1) / 6f, shot.heavy);
            if (shot.hitAge < 0)
                InkVisuals.Shot(shot.pos - Main.screenPosition, shot.dir, Math.Max(0, shot.traveled - 21), shot.heavy, shot.id);
            else
                InkVisuals.Impact(shot.pos - Main.screenPosition, shot.dir, shot.hitAge / (shot.heavy ? 20f : 11f),
                    shot.heavy, shot.critical, Radius, shot.id);
        }
    }
}
