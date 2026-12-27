using System;
using System.Numerics;

namespace FocusProbe;

// A tracked zero leaves the ball active and stationary. A lost track zeros
// speed immediately, then closes the field unless tracking promptly recovers.
internal sealed class BlueControl
{
    internal const int GraceMs = 330, StaleMs = 125, MaxMs = 12000, CloseTicks = 12;
    internal const float Radius = 128f, Speed = 234f, Offset = 160f;
    private readonly long castAt;
    private readonly int sourceCast;
    private int sourceLast;
    private long lastAt, lostAt = -1;
    private float axis;
    private BlueMotion motion;
    internal bool Launched => motion != null;
    internal bool Active => motion?.Controlled == true;
    internal int Ticks { get; private set; }
    internal int Closing { get; private set; }
    internal bool Finished => Closing >= CloseTicks;
    internal Vector2 Center => motion == null ? default : new((float)motion.X, (float)motion.Y);
    internal float Axis(long now) => Active && now - lastAt < StaleMs ? axis : 0f;
    internal bool Tracked(long now) => Active && lostAt < 0 && now - lastAt < StaleMs;
    internal bool Expired(long now) => now - castAt >= MaxMs || now - lastAt >= GraceMs
        || (lostAt >= 0 && now - lostAt >= GraceMs);

    internal BlueControl(int sourceTime, long localTime)
    {
        castAt = lastAt = localTime;
        sourceCast = sourceLast = sourceTime;
    }

    internal void Launch(Vector2 player, int facing)
    {
        if (Launched) return;
        motion = new BlueMotion(player.X, player.Y - 40f, facing, Offset, Speed, StaleMs * .001);
        motion.SetAxis(axis, lastAt * .001);
    }

    internal bool Receive(CastEvent e, long now) =>
        !Expired(now) && Apply(e, now, false);

    // Only coalesced, uninterrupted input measured by the socket reader can
    // bridge a render hitch. Never replay older positions or extend the cast.
    internal bool Resume(CastEvent e, long now, long firstAt, long receivedAt, int firstSource)
    {
        if (!Active || !e.Tracked || lostAt >= 0 || now - castAt >= MaxMs ||
            firstAt < lastAt || firstAt - lastAt >= StaleMs ||
            firstSource <= sourceLast || firstSource - sourceLast >= StaleMs ||
            receivedAt < firstAt || now < receivedAt || now - receivedAt >= StaleMs ||
            e.TimeMs <= firstSource) return false;
        long lag = (now - castAt) - (e.TimeMs - sourceCast);
        return lag >= -75 && lag < StaleMs && Apply(e, receivedAt, true);
    }

    private bool Apply(CastEvent e, long now, bool resuming)
    {
        if (e.Kind != "AXIS" || e.Skill != PracticeSkill.Blue
            || e.Axis is < -1000 or > 1000 || (!e.Tracked && e.Axis != 0)
            || e.TimeMs <= sourceLast || e.TimeMs - sourceCast >= MaxMs) return false;
        long delay = (now - castAt) - (e.TimeMs - sourceCast);
        if (delay < -75) return false;
        sourceLast = e.TimeMs;
        if (delay >= StaleMs) return !resuming;  // a delayed frame cannot renew control
        if (e.Tracked) lostAt = -1;
        else if (lostAt < 0) lostAt = now;
        lastAt = now;
        axis = e.Tracked ? e.Axis / 1000f : 0f;
        // Multiple packets can arrive in the same input update. Apply only
        // the latest command on the next world tick.
        return true;
    }

    internal void Stop()
    {
        axis = 0f;
        motion?.End();
    }

    internal void Step(long now)
    {
        if (!Launched || Finished) return;
        if (!Active) { Closing++; return; }
        motion.SetAxis(axis, lastAt * .001);
        motion.Advance(now * .001, 1d / 60);
        ++Ticks;
    }
}
