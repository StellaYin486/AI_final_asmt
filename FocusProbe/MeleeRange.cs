using System;
using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;
using Terraria.GameContent;
using Terraria.ID;
using Terraria.ModLoader;

namespace FocusProbe;

public sealed partial class FocusSystem
{
    private MeleeRange melee;
    // Only opt in for a dedicated coaching run. The combat timeline,
    // hit checks and local diagnostic counters never depend on this flag.
    public static bool MeleeHintsEnabled { get; } =
        Environment.GetEnvironmentVariable("FOCUS_MELEE_HINTS") == "1";
    public bool MeleeEnabled => melee != null;
    public bool MeleeMode => melee?.Enabled == true;
    public string MeleeStage => melee?.Seq.Phase.ToString() ?? "Idle";
    public int MeleeStep => melee?.Seq.Step ?? 0;
    public int MeleeFrame => melee?.Seq.Frame ?? 0;
    public int MeleeChain => melee?.Seq.Chain ?? 0;
    public int MeleeFlashes => melee?.Flashes ?? 0;
    public int MeleeHits => melee?.Hits ?? 0;
    public int MeleeWindows => melee?.Windows ?? 0;
    public string MeleeFeedback => melee?.Seq.Feedback.ToString() ?? "None";
    public bool MeleeInputDown => melee?.Seq.ButtonDown == true;
    public int MeleeCueDraws => melee?.CueDraws ?? 0;
    public int MeleeCutAge => melee?.CutAge ?? -1;

    public void StartMeleePractice(NPC[] targets)
    {
        if (!InWorld || PracticeEnabled || targets?.Length != 3) return;
        foreach (NPC n in targets)
            if (!MeleeRange.Valid(n)) return;
        StartInkPractice(targets);
        melee = new MeleeRange((NPC[])targets.Clone());
    }

    public void StopMeleePractice()
    {
        if (melee != null) EndPractice();
    }

    internal bool PoseMelee(Player player) => MeleeMode && melee.Pose(player);

    // Drills keep the explicit list. Live play always checks the combat filter.
    private sealed partial class MeleeRange
    {
        internal readonly MeleeSequence Seq = new();
        internal int Flashes, Hits, Windows, CueDraws;
        internal bool Enabled { get; private set; } = true;
        internal int CutAge => Seq.Phase switch
        {
            MeleePhase.Chase when Seq.Chain == 3 && Seq.Frame >= 32 && CanFinish() => Seq.Frame - 32,
            MeleePhase.Finale when Seq.Frame <= 20 => Seq.Frame + 5,
            _ => -1
        };

        private readonly NPC[] targets;
        private readonly FocusSystem combat;
        internal bool Tracking(NPC n)=>focus==n && Seq.Phase!=MeleePhase.Idle;
        private readonly List<Spark> fx = new();
        private readonly record struct Spark(Vector2 Point, int Direction, int Type, int Born);
        private int tick, dir = 1, idle, misses, lastFlash;
        private readonly float home;
        private NPC marked, focus;
        private Player posed;
        private bool holdBody, lift, airborne;
        private NPC returning;
        private Vector2 anchor, start, destination, beforeLift, impact, launch;
        private readonly Vector2[] trail = new Vector2[3];
        private const int Echo = -10;
        private static readonly int[] Damage = { 0, 10, 12, 18, 32 };
        private static readonly int[] FlashDamage = { 60, 80, 100, 180 };

        internal MeleeRange(NPC[] selected, FocusSystem owner=null)
        {
            targets = selected;
            combat=owner;
            home = Main.LocalPlayer.Center.X;
        }
        internal static bool Valid(NPC n) => n != null && n.active && n.life > 0 &&
            n.type == NPCID.BlueSlime && !n.friendly && n.aiStyle == -1 &&
            (uint)n.whoAmI < (uint)Main.maxNPCs && ReferenceEquals(Main.npc[n.whoAmI], n);

        private bool EligibleEnemy(NPC n)=>combat!=null ? CanHurt(n) : Valid(n);
        private static float Unit(float value) => Math.Clamp(value, 0f, 1f);
        private static float Ease(float v) { v = Unit(v); return v * v * (3f - 2f * v); }
        private static Vector2 Side(int dir, float x, float y = 0) => new(dir * x, y);
        private static bool Visible(Vector2 source, NPC n) =>
            Collision.CanHitLine(source, 1, 1, n.position, n.width, n.height);
        private static bool Near(Vector2 spot, NPC n, float radius) =>
            Vector2.DistanceSquared(Vector2.Clamp(spot, n.position, n.position + n.Size), spot) <= radius * radius;

        // Sweep in small increments, even at the high point of the fourth dash.
        // Impact coordinates and trails use the distance actually travelled.
        private static Vector2 Sweep(Vector2 from, Vector2 to, int w, int h)
        {
            Vector2 delta = to - from;
            int steps = Math.Max(1, (int)MathF.Ceiling(delta.Length() / 3f));
            Vector2 safe = from;
            for (int i = 1; i <= steps; i++)
            {
                Vector2 p = from + delta * (i / (float)steps);
                if (!WorldGen.InWorld((int)p.X / 16, (int)p.Y / 16, 10) ||
                    Collision.SolidCollision(p - new Vector2(w, h) * .5f, w, h)) break;
                safe = p;
            }
            return safe;
        }

        private void Pin(Player p, Vector2 point)
        {
            holdBody = true;
            anchor = Sweep(p.Center, point, p.width, p.height);
            p.Center = anchor;
            p.velocity = Vector2.Zero;
            p.fallStart = (int)p.position.Y / 16;
        }

        internal void AfterPlayer()
        {
            if (!holdBody || !InWorld) return;
            Player p = Main.LocalPlayer;
            p.Center = anchor;
            p.velocity = Vector2.Zero;
            p.fallStart = (int)p.position.Y / 16;
        }

        private void Move(NPC n, Vector2 to)
        {
            if (!EligibleEnemy(n) || combat!=null && combat.VoidHeld(n))return;
            if (combat!=null && combat.Rival(n)){combat.duel.Carry(to);return;}
            if (combat!=null && HeavyBody(n))return;
            n.Center = Sweep(n.Center, to, n.width, n.height);
            n.velocity = Vector2.Zero;
        }

        private void RestorePose()
        {
            if (posed == null) return;
            posed.fullRotation = 0;
            posed.fullRotationOrigin = Vector2.Zero;
            posed = null;
        }

        private void EndTracking()
        {
            if (lift && EligibleEnemy(focus)) Move(focus, beforeLift);
            else if (airborne && EligibleEnemy(focus)) Move(focus, new Vector2(focus.Center.X, impact.Y));
            lift = airborne = holdBody = false;
            marked = focus = null;
            RestorePose();
        }

        internal void Interrupt()
        {
            Seq.Interrupt();
            EndTracking();
            fx.Clear();
            idle = misses = lastFlash = 0;
        }

        internal void SwitchMode()
        {
            Interrupt();
            Enabled = !Enabled;
        }

        private void SparkAt(Vector2 p, int type) => fx.Add(new(p, dir, type, tick));

        private void Hurt(NPC n, int amount)
        {
            if(combat!=null)
            {
                if(combat.Damage(n,amount*15,new Vector2(dir,0),style:amount>=60?Tone.Black:Tone.Ordinary)>0)Hits++;
                return;
            }
            n.StrikeNPC(new NPC.HitInfo { Damage = amount, Crit = false, HitDirection = dir,
                Knockback = 0f, DamageType = DamageClass.Generic });
            if (n.active && n.life <= 300) n.life = n.lifeMax;
            Hits++;
        }

        private void Basic(Player player)
        {
            int step = Seq.Step;
            Vector2 origin = player.Center, point = origin + Side(dir, step == 4 ? 43 : step == 3 ? 35 : 29, -4);
            bool hit = false;
            foreach (var n in targets)
            {
                if (!EligibleEnemy(n) || !Near(point, n, step == 4 ? 65 : 15) || !Visible(origin, n)) continue;
                if (step < 4 && (n.Center.X - origin.X) * dir < 0) continue;
                Hurt(n, Damage[step]);
                hit = true;
                if (step != 4) break;
            }
            if (hit || step == 4)
            {
                SparkAt(point,-step);
                combat?.BasicBeat(point,new Vector2(dir,0),step,step>=3);
            }
            Seq.Resolve(hit);
        }

        private void BeginChase(Player p)
        {
            start = p.Center;
            if (Seq.Chain == 0)
            {
                focus = null;
                float nearest = 110f;
                foreach (NPC n in targets)
                {
                    if (!EligibleEnemy(n) || !Visible(start, n)) continue;
                    Vector2 d = n.Center - start;
                    if (d.X * dir <= 0 || Math.Abs(d.Y) > 35f || d.Length() > nearest) continue;
                    nearest = d.Length();
                    focus = n;
                }
            }
            else focus = marked;
            if (!EligibleEnemy(focus) || Vector2.Distance(start, focus.Center) > 285f || !Visible(start, focus))
            {
                focus = null;
                destination = start + Side(dir, 16);
                return;
            }
            dir = focus.Center.X < p.Center.X ? -1 : 1;
            beforeLift = focus.Center;
            destination = focus.Center - Side(dir, Seq.Chain == 3 ? 18 : 36);
        }

        private bool CanFinish() => EligibleEnemy(focus) && focus == marked &&
            Near(Main.LocalPlayer.Center, focus, 52) && Visible(Main.LocalPlayer.Center, focus);

        private void Pursue(Player p)
        {
            int f = Seq.Frame;
            if (f == 0) BeginChase(p);
            bool fourth = Seq.Chain == 3 && EligibleEnemy(focus);
            int duration = Seq.Chain == 0 ? 12 : 24;
            float u = Ease((f - 2f) / (duration - 2));
            Vector2 pos = Vector2.Lerp(start, destination, u);
            if (fourth)
            {
                lift = true;
                Move(focus, beforeLift - Vector2.UnitY * (39f * Ease((f - 8) / 16f)));
                float y = f < 22 ? 119f * (1f - MathF.Pow(1 - Unit((f - 4) / 18f), 2))
                    : 119f - 49f * MathF.Pow(Unit((f - 22) / 15f), 2);
                // Frozen and boss-sized targets stay put. Follow the real body
                // down to contact even if the target cannot be lifted.
                if(combat!=null && (combat.VoidHeld(focus) || HeavyBody(focus) &&
                    !(combat.Rival(focus) && combat.duel.Reeling)))
                    y-=39f*Ease((f-22)/15f);
                pos.Y -= y;
            }
            Pin(p, pos);
            if (Seq.Chain > 0 && (f == 5 || f == 11 || f == 17 || fourth && f == 22))
                SparkAt(anchor, Echo);
            if (!Seq.NeedsHit) return;
            bool hit = EligibleEnemy(focus) && (Seq.Chain == 0 || focus == marked) &&
                Visible(p.Center, focus) && Near(p.Center, focus, fourth ? 48 : 42);
            int number = Seq.Chain + 1;
            Seq.Resolve(hit);
            if (!hit)
            {
                misses = 36;
                EndTracking();
                return;
            }
            marked = focus;
            Flashes++;
            lastFlash = number;
            returning = combat==null || combat.IsLaneDummy(focus) ? focus : null;
            impact = focus.Center;
            if (number<4) combat?.BasicBeat(impact,new Vector2(dir,0),4+number,true);
            if (number < 4)
            {
                Hurt(focus, FlashDamage[number - 1]);
                SparkAt(impact - Side(dir, 10), number);
            }
            else
            {
                // The first 21 ticks of Finale finish the 26-tick insert.
                // Apply the strike once here. The later arcs are visual only.
                Hurt(focus, FlashDamage[3]);
                launch = anchor;
                marked = null;
            }
        }

        private void Impact(Player p)
        {
            int f = Seq.Frame;
            if (f < 9) Pin(p, anchor);
            if (f < 9 || f > 35) return;
            float u = Unit((f - 8) / 27f);
            float push = Seq.Chain == 3 ? 94f : 123f;
            airborne = f < 35;
            Move(focus, impact + Side(dir, push * (1 - MathF.Pow(1 - u, 2.25f)), -80f * u * (1 - u)));
        }

        private void Finish(Player p)
        {
            int f = Seq.Frame;
            if (f <= 53)
            {
                float u = Unit((f - 24) / 29f);
                Pin(p, launch + Side(dir, 38f * Ease(u), (beforeLift.Y - launch.Y) * u * (.5f + .5f * u)));
            }
            if (f == 25)
            {
                SparkAt(impact - Side(dir, 9, 8), 4);
                combat?.BasicBeat(impact,new Vector2(dir,.9f),8,true);
            }
            if (f >= 25 && f <= 52)
            {
                float u = Unit((f - 24) / 28f);
                float fall = beforeLift.Y + (p.height - focus.height) * .5f - impact.Y;
                Move(focus, impact + Side(dir, 194f * u * (1.29f - .29f * u), fall * u * (.39f + .61f * u)));
                if (f is 26 or 33 or 40) trail[(f - 26) / 7] = focus.Center;
                if (f is 31 or 38 or 45) SparkAt(trail[(f - 31) / 7], 5);
                if (f == 52)
                {
                    SparkAt(focus.Bottom, 6);
                    lift = false;
                }
            }
        }

        internal void Update(Vector2 aim, bool locked)
        {
            if (!Enabled) return;
            tick++;
            holdBody = false;
            for (int i = fx.Count - 1; i >= 0; --i)
                if (tick - fx[i].Born >= (fx[i].Type == Echo ? 5 : 26)) fx.RemoveAt(i);
            if (locked || Main.playerInventory ||
                Main.LocalPlayer.mount.Active || Main.LocalPlayer.gravDir < 0)
            {
                Interrupt();
                return;
            }
            var p = Main.LocalPlayer;
            if ((Seq.Phase == MeleePhase.Impact || Seq.Phase == MeleePhase.Finale && combat==null ||
                Seq.Phase == MeleePhase.Window && Seq.Chain > 0) && !EligibleEnemy(focus))
            {
                Interrupt();
                return;
            }
            if (misses > 0) misses--;
            Seq.Tick(Main.mouseLeft, p.mouseInterface);
            if (Seq.Phase == MeleePhase.Idle)
            {
                if (focus != null) EndTracking();
                if (returning != null && ++idle > 42)
                {
                    // Only return the local practice dummy. Never teleport the player.
                    int side = p.Center.X > home + 270f ? -1 : 1;
                    Move(returning, p.Center + Side(side, 46));
                    returning = null;
                }
                return;
            }
            idle = 0;
            if (Seq.Phase == MeleePhase.Basic && Seq.Frame == 0 && Seq.Step == 1)
            {
                dir = aim.X < 0 ? -1 : 1;
                lastFlash = misses = 0;
            }
            p.ChangeDir(dir);
            if (Seq.Phase == MeleePhase.Window && Seq.Frame == 0)
            {
                Windows++;
                combat?.audio?.Cue("Signal",p.Center,.34f,.03f*Seq.Chain);
            }
            if(Seq.Phase==MeleePhase.Chase && Seq.Frame==3)
                combat?.audio?.Cue("Step",p.Center,.53f,Seq.Chain==3?-.27f:.045f*Seq.Chain);
            if (Seq.Phase == MeleePhase.Chase) Pursue(p);
            else if (Seq.Phase == MeleePhase.Impact) Impact(p);
            else if (Seq.Phase == MeleePhase.Finale) Finish(p);
            else if (Seq.NeedsHit) Basic(p);
        }
    }
}
