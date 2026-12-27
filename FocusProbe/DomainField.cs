using System;
using System.Numerics;

namespace FocusProbe;

// The field outlives its input connection. A screen resize or a moving player
// must not move its centre or change its reach after the commit.
internal sealed class DomainField
{
    internal const int HoldMs = 1500, ExpansionTicks = 14, FreezeTicks = 240, Lifetime = 276;
    internal Vector2 Center { get; }
    internal float Radius { get; }
    internal int Ticks { get; private set; }
    internal bool Freezing => Ticks < FreezeTicks;
    internal bool Finished => Ticks >= Lifetime;
    internal float Seconds => Ticks / 60f;
    internal DomainField(Vector2 feet, float radius)
    {
        if (!float.IsFinite(radius) || radius <= 0) throw new ArgumentOutOfRangeException(nameof(radius));
        Center = feet;
        Radius = radius;
    }
    internal void Step() { if (!Finished) Ticks++; }
    internal bool Covers(Vector2 point)
    {
        float u = Math.Min(1f, Ticks / (float)ExpansionTicks);
        float reach = Math.Min(108f, Radius) + (Radius - Math.Min(108f, Radius)) *
                      (1f - (1f - u) * (1f - u) * (1f - u));
        return Freezing && Vector2.DistanceSquared(Center, point) <= reach * reach;
    }
}
