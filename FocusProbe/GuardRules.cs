using System;
using System.Numerics;

namespace FocusProbe;

// Coordinates are relative to the player at each endpoint. A shot crossing
// both sides between updates must still be caught at the near edge.
internal static class GuardGeometry
{
    internal static bool TryBlock(Vector2 previousRelative, Vector2 nextRelative, float radius, out Vector2 point)
    {
        point = default;
        if (!(radius > 0) || !float.IsFinite(radius) ||
            !float.IsFinite(previousRelative.X) || !float.IsFinite(previousRelative.Y) ||
            !float.IsFinite(nextRelative.X) || !float.IsFinite(nextRelative.Y)) return false;
        double x = previousRelative.X, y = previousRelative.Y;
        double dx = nextRelative.X - x, dy = nextRelative.Y - y;
        double c = x*x + y*y - (double)radius * radius;
        if (c <= 0) { point = previousRelative; return true; }
        double a = dx*dx + dy*dy, b = x*dx + y*dy;
        if (b >= 0 || a == 0) return false;
        double det = b*b - a*c;
        if (det < 0) return false;
        double time = c / (-b + Math.Sqrt(det));
        if (time > 1) return false;
        point = new Vector2((float)(x + time*dx), (float)(y + time*dy));
        return true;
    }
}

// One independent strike owns the warning and its single damage frame.
// There is deliberately no global window in which ordinary shots can pass.
internal sealed class WarnedStrike
{
    internal const int TrackTicks = 36, LockTicks = 72;
    internal const float HalfWidth = 32f;
    internal int Age { get; private set; }
    internal bool Locked => Age >= TrackTicks;
    internal bool Finished => Age >= TrackTicks + LockTicks;
    internal float CenterX { get; private set; }
    private bool suspended;

    internal bool Step(float playerX, float playerHalfWidth, bool frozen)
    {
        if (Finished) return false;
        if (frozen) { suspended = true; return false; }
        if (!float.IsFinite(playerX) || !float.IsFinite(playerHalfWidth) || playerHalfWidth < 0)
        {
            suspended = true;
            return false;
        }
        if (suspended) { Age = 0; suspended = false; }
        if (!Locked) CenterX = playerX;
        Age++;
        return Finished && MathF.Abs(playerX - CenterX) <= HalfWidth + playerHalfWidth;
    }
}
