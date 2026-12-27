using System;
using System.Numerics;
using System.Collections.Generic;

namespace FocusProbe;

// No Terraria state here. These rules are shared by the game and the replay tests.
internal enum VioletZone { Miss, Rift, Edge, Small, Heart }

internal static class StrikeRules
{
    internal const int RedDirect = 6400, RedBlast = 3100;
    internal const int BluePulse = 2350, BlueBrush = 540, BlueInterval = 12;
    internal const int PurpleHeart = 999_999, PurpleEdge = 4600, PurpleTear = 1370;
    internal const float CoreFraction = .34f, BlueBody = 31.5f;

    internal static int Damage(VioletZone zone, float ratio) => zone switch
    {
        VioletZone.Heart => PurpleHeart,
        VioletZone.Edge => PurpleEdge,
        VioletZone.Small => 1850 + (int)(2150f * Math.Clamp(ratio,0f,1f)),
        VioletZone.Rift => (int)(PurpleTear * Math.Clamp(ratio, .4f, 1f)),
        _ => 0
    };

    // Squared distance between a segment and an axis-aligned target, including
    // grazing a corner. Insensitive to frame rate, travel direction and target size.
    internal static float GapSquared(Vector2 a, Vector2 b, Vector2 center, Vector2 half)
    {
        Vector2 d = b - a, lo = center - half, hi = center + half;
        float enter = 0, exit = 1;
        static bool Slab(float p, float v, float min, float max, ref float l, ref float h)
        {
            if (Math.Abs(v) < 1e-6f) return p >= min && p <= max;
            float x = (min-p)/v, y = (max-p)/v;
            l = MathF.Max(l, MathF.Min(x,y));
            h = MathF.Min(h, MathF.Max(x,y));
            return l <= h;
        }
        if (Slab(a.X,d.X,lo.X,hi.X,ref enter,ref exit) &&
            Slab(a.Y,d.Y,lo.Y,hi.Y,ref enter,ref exit)) return 0;
        float best = MathF.Min(Vector2.DistanceSquared(a,Vector2.Clamp(a,lo,hi)),
                                Vector2.DistanceSquared(b,Vector2.Clamp(b,lo,hi)));
        float length = d.LengthSquared();
        if (length < 1e-8f) return best;
        for (int i=0; i<4; i++)
        {
            Vector2 c = new((i&1)==0 ? lo.X : hi.X, i<2 ? lo.Y : hi.Y);
            float t = Math.Clamp(Vector2.Dot(c-a,d)/length,0,1);
            best = MathF.Min(best, Vector2.DistanceSquared(c,a+t*d));
        }
        return best;
    }
}

// Instance lifetime is exactly one cast. All segments of a worm can use the same
// owner id. The heart supersedes an earlier graze even within the 12-tick ICD.
internal sealed class VioletStrikes
{
    private readonly HashSet<int> hearts = new();
    private readonly Dictionary<int,int> next = new();

    internal VioletZone Zone(PurpleFlight p, Vector2 at, Vector2 half)
    {
        if (p.Finished) return VioletZone.Miss;
        float r = p.Radius;
        // Include point blank targets between shoulder and muzzle. A box entirely
        // behind the caster is outside the attack even at full orb diameter.
        var origin=p.Start-p.Direction*PurpleFlight.Muzzle;
        if (Vector2.Dot(at-origin,p.Direction)+Vector2.Dot(half,Vector2.Abs(p.Direction))<0)
            return VioletZone.Miss;
        if (p.Ticks <= PurpleFlight.FlightTicks)
        {
            float step = PurpleFlight.Range / (float)PurpleFlight.FlightTicks;
            Vector2 from = p.Ticks == 0 ? p.Start - p.Direction * PurpleFlight.Muzzle :
                p.Start + p.Direction * Math.Max(0f,p.Distance-step);
            float gap = StrikeRules.GapSquared(from,p.Center,at,half);
            if (gap <= r*r)
            {
                if (!p.Full) return VioletZone.Small;
                float core = r * StrikeRules.CoreFraction;
                if (gap <= core*core) return VioletZone.Heart;
                // Reserve the next two ticks for the approaching core. This
                // prevents a low-HP enemy directly ahead dying to the rim first.
                var ahead = p.Start + p.Direction * Math.Min(PurpleFlight.Range,p.Distance+step*3f);
                if (StrikeRules.GapSquared(p.Center,ahead,at,half) <= core*core)
                    return VioletZone.Miss;
                return VioletZone.Edge;
            }
        }
        float along = Math.Clamp(Vector2.Dot(at - p.Start, p.Direction), 0f, p.Distance);
        float width = p.OpeningAt(along) * r * .16f;
        if (width <= 0) return VioletZone.Miss;
        Vector2 pos=p.Start+p.Direction*along;
        return Vector2.DistanceSquared(pos, Vector2.Clamp(pos,at-half,at+half)) <= width*width
            ? VioletZone.Rift : VioletZone.Miss;
    }

    internal bool Claim(int id,int tick,VioletZone zone)
    {
        if (zone == VioletZone.Miss) return false;
        if (zone == VioletZone.Heart)
        {
            if (!hearts.Add(id)) return false;
        }
        else if (next.TryGetValue(id, out int at) && tick < at) return false;
        next[id] = tick + PurpleFlight.PulseInterval;
        return true;
    }
}
