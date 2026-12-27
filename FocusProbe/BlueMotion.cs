using System;

namespace FocusProbe;

// One instance per cast. All positions and distances are in world units.
// Only the initial spawn uses the player's position and facing.
internal sealed class BlueMotion
{
    public double X { get; private set; }
    public double Y { get; }
    public bool Controlled { get; private set; } = true;

    private readonly double maxSpeed;
    private readonly double staleSeconds;
    private double axis;
    private double sampleTime = double.NegativeInfinity;

    public BlueMotion(double playerX, double playerY, int facing, double offset,
                      double maxSpeed, double staleSeconds)
    {
        if (facing != -1 && facing != 1) throw new ArgumentOutOfRangeException(nameof(facing));
        if (!double.IsFinite(offset) || offset < 0) throw new ArgumentOutOfRangeException(nameof(offset));
        if (!double.IsFinite(maxSpeed) || maxSpeed < 0) throw new ArgumentOutOfRangeException(nameof(maxSpeed));
        if (!double.IsFinite(staleSeconds) || staleSeconds <= 0)
            throw new ArgumentOutOfRangeException(nameof(staleSeconds));
        X = playerX + facing * offset;
        Y = playerY;
        this.maxSpeed = maxSpeed;
        this.staleSeconds = staleSeconds;
    }

    // Timestamps use the same monotonic clock as Advance. Incoming updates
    // replace the speed command and never displace the effect directly.
    public void SetAxis(double value, double timestamp)
    {
        if (!Controlled || !double.IsFinite(timestamp) || timestamp <= sampleTime) return;
        sampleTime = timestamp;
        axis = double.IsFinite(value) ? Math.Clamp(value, -1d, 1d) : 0;
    }

    // One normal-speed world step starting at now, without any focus multiplier.
    public void Advance(double now, double dt)
    {
        if (!Controlled || !double.IsFinite(now) || !double.IsFinite(dt) || dt <= 0) return;
        double age = now - sampleTime;
        if (age < 0 || age >= staleSeconds) return;
        X += axis * maxSpeed * Math.Min(dt, staleSeconds - age);
    }

    // Ending control leaves the effect at its world position.
    public void End() => Controlled = false;
}
