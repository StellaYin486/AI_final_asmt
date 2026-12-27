using System;
using System.Collections.Generic;
using System.Numerics;

namespace FocusProbe;

// Immutable release geometry. Once launched, nothing depends on the camera,
// the player or the pointer. Time is measured in world updates only.
internal sealed class PurpleFlight
{
    internal const int Range = 720, FlightTicks = 54, Lifetime = 113, FullMs = 620;
    internal const int PulseInterval = 12;
    internal const float Muzzle = 31f, PlayerHeight = 42f;
    internal readonly VioletStrikes Strikes = new();
    private readonly Dictionary<int, int> nextContact = new();
    internal Vector2 Start { get; }
    internal Vector2 Direction { get; }
    internal int ChargeMs { get; }
    internal bool Full => ChargeMs >= FullMs;
    internal float Ratio => Math.Min(1f, ChargeMs / (float)FullMs);
    internal float Radius => PlayerHeight * .5f * (Full ? 2.2f : 1.1f + .7f * Ratio);
    // The live damage solver and the zero-damage replay share this early-release ratio.
    internal float Strength => Full ? 1f : .4f + .4f * Ratio;
    internal int Ticks { get; private set; }
    internal float Age => Ticks / 60f;
    internal float Distance => Range * (Math.Min(Ticks, FlightTicks) / (float)FlightTicks);
    internal Vector2 Center => Start + Direction * Distance;
    internal int Contacts { get; private set; }
    internal void RecordStrike() => Contacts++;
    internal bool Finished => Ticks >= Lifetime;

    internal PurpleFlight(Vector2 start, Vector2 direction, int chargeMs)
    {
        if (chargeMs < 0 || !float.IsFinite(direction.LengthSquared())
            || Math.Abs(direction.LengthSquared() - 1f) > .0001f)
            throw new ArgumentException("Invalid purple flight.");
        (Start, Direction, ChargeMs) = (start, direction, chargeMs);
    }

    internal void Step()
    {
        if (!Finished) Ticks++;
    }

    private static float Smooth(float x)
    {
        x = Math.Clamp(x, 0f, 1f);
        return x * x * (3f - 2f * x);
    }

    // A slice's age starts when the ball reaches that slice. The last slice
    // closes 0.98 s after the ball reaches maximum range.
    internal static float Openness(float ageSeconds)
        => Smooth(ageSeconds / .13f) * (1f - Smooth((ageSeconds - .42f) / .56f));

    internal float OpeningAt(float along)
    {
        if (along < 0 || along > Distance || Finished) return 0;
        return Openness(Age - along * (FlightTicks / 60f / Range));
    }

    // A single cooldown per target shared by the ball and the open fissure.
    // Return a dry-run contact, not a Terraria strike. Probe only real world ticks.
    internal bool TryContact(int id, Vector2 center, Vector2 halfSize)
    {
        if (Finished || (nextContact.TryGetValue(id, out int until) && until > Ticks)) return false;
        Vector2 min = center - halfSize, max = center + halfSize;
        bool touchesOrb = Ticks <= FlightTicks &&
            Vector2.DistanceSquared(Center, Vector2.Clamp(Center, min, max)) <= Radius * Radius;
        if (!touchesOrb)
        {
            float along = Math.Clamp(Vector2.Dot(center - Start, Direction), 0f, Distance);
            float width = OpeningAt(along) * Radius * .16f;
            if (width <= 0) return false;
            Vector2 point = Start + Direction * along;
            if (Vector2.DistanceSquared(point, Vector2.Clamp(point, min, max)) > width * width)
                return false;
        }
        nextContact[id] = Ticks + PulseInterval;
        ++Contacts;
        return true;
    }
}
