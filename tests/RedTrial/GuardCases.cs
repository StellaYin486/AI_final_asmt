using System.Numerics;
using FocusProbe;

internal static partial class Program
{
    private static void GuardCases()
    {
        void Block(Vector2 start, Vector2 end, Vector2 first)
        {
            Check(GuardGeometry.TryBlock(start, end, 5f, out var hit));
            Check(Vector2.DistanceSquared(hit, first) < 1e-6f);
        }

        // Both endpoints may be outside when either the shot or player moves quickly.
        Block(new(-100, 3), new(100, 3), new(-4, 3));
        Block(new(-8, 5), new(8, 5), new(0, 5));
        Block(new(1, 2), new(15, 2), new(1, 2));
        Block(new(3, 4), new(3, 4), new(3, 4));
        Block(Vector2.Zero, Vector2.Zero, Vector2.Zero);
        Check(!GuardGeometry.TryBlock(new(-8, 5.1f), new(8, 5.1f), 5f, out _));
        Check(!GuardGeometry.TryBlock(new(8, 0), new(6, 0), 5f, out _));
        Check(!GuardGeometry.TryBlock(new(8, 0), new(8, 0), 5f, out _));
        Passed("relative swept interception uses first contact, including grazing and initial overlap");

        foreach (float value in new[] { 0f, -1f, float.NaN, float.PositiveInfinity, float.NegativeInfinity })
        {
            Check(!GuardGeometry.TryBlock(Vector2.Zero, Vector2.One, value, out _));
            if (float.IsFinite(value)) continue;
            Check(!GuardGeometry.TryBlock(new(value, 0), Vector2.Zero, 5f, out _));
            Check(!GuardGeometry.TryBlock(Vector2.Zero, new(0, value), 5f, out _));
        }
        Passed("invalid guard radii and non-finite segment coordinates fail closed");

        const float half = 10f;
        const int total = WarnedStrike.TrackTicks + WarnedStrike.LockTicks;
        WarnedStrike BeforeImpact()
        {
            var strike = new WarnedStrike();
            Check(strike.Age == 0 && !strike.Locked && !strike.Finished);
            for (int i = 1; i < total; ++i)
            {
                float x = i - WarnedStrike.TrackTicks;
                Check(!strike.Step(x, half, false));
                Check(strike.Age == i && !strike.Finished);
                Check(strike.Locked == (i >= WarnedStrike.TrackTicks));
                Check(strike.CenterX == Math.Min(0f, x));
            }
            return strike;
        }

        var direct = BeforeImpact();
        Block(new(-19, 0), new(3, 0), new(-5, 0));
        Check(direct.Step(0, half, false) && direct.Finished);
        Block(new(19, 0), new(-3, 0), new(5, 0));
        Block(new(0, 19), new(0, -19), new(0, 5));
        Check(!direct.Step(0, half, false));
        Passed("three ordinary shots remain independently blockable on the single warned hit frame");

        foreach (var side in new[] { -1, 1 })
        {
            float edge = WarnedStrike.HalfWidth + half;
            var touch = BeforeImpact();
            Check(touch.Step(side * edge, half, false) && touch.Finished);
            var evade = BeforeImpact();
            Check(!evade.Step(side * (edge + .25f), half, false) && evade.Finished);
            Check(!evade.Step(0, half, false));
        }
        Passed("locked lane includes contact at either edge, a late sidestep avoids the entire strike");

        var frozen = BeforeImpact();
        for (int i = 0; i < total + 1; i++)
        {
            Check(!frozen.Step(100, half, true));
            Check(frozen.Age == total - 1 && frozen.CenterX == 0 && !frozen.Finished);
        }
        for (int i = 1; i < total; i++)
        {
            Check(!frozen.Step(100, half, false));
            Check(frozen.Age == i && frozen.CenterX == 100 && !frozen.Finished);
        }
        Check(frozen.Step(100, half, false) && frozen.Finished);
        Check(!frozen.Step(100, half, true));
        for (int i = 0; i <= total; i++)
            Check(!frozen.Step(100, half, false) && frozen.Finished);
        Passed("freeze on impact delays the strike, thaw requires a full new warning and cannot revive spent hits");
    }
}
