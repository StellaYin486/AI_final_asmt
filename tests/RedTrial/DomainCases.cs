using System.Numerics;
using FocusProbe;

internal static partial class Program
{
    private static void DomainCases()
    {
        const PracticeSkill skill = PracticeSkill.Void;
        var seal = new CastEvent("LOCK", 310, Skill: skill);
        var expand = new CastEvent("CAST", 1810, 1500, skill);
        var origin = new Vector2(735, 249);

        PracticeTrial Sealed()
        {
            var t = new PracticeTrial();
            Check(t.Begin(0, skill));
            t.Accept(Ready, 5, default);
            t.Accept(seal, 310, default);
            Check(t.Skill == skill && t.Stage == CastStage.Charging && t.Focusing);
            Check(t.Domain == null && t.Energy == 1 && t.Shots == 0);
            return t;
        }

        PracticeTrial Confirmed()
        {
            var t = Sealed();
            t.Accept(expand, 1810, Vector2.UnitX);
            Check(t.Stage == CastStage.Pending && !t.Focusing && !t.Listens);
            Check(t.Domain == null && t.Energy == 1 && t.Shots == 0);
            return t;
        }

        foreach (var invalid in new[] {
            new CastEvent("CAST", 1809, 1499, skill), new CastEvent("CAST", 1900, 1499, skill),
            new CastEvent("CAST", 1809, 1500, skill), new CastEvent("CAST", 1810, 1500, PracticeSkill.Blue)
        })
        {
            var rejected = Sealed();
            rejected.Accept(invalid, invalid.TimeMs, Vector2.UnitX);
            NoLaunch(rejected, invalid.TimeMs + 1);
            Check(rejected.Domain == null);
        }
        Passed("domain requires 1500 ms of effective hold within elapsed time and the same locked skill");

        var aborted = Sealed();
        aborted.Accept(new CastEvent("CANCEL"), 1200, default);
        aborted.Accept(expand, 1810, Vector2.UnitX);
        NoLaunch(aborted, 1811);
        var pending = Confirmed();
        pending.Cancel();
        NoLaunch(pending, 1811);
        NoLaunch(Confirmed(), 1811, allowed: false);
        Check(aborted.Domain == null && pending.Domain == null);
        Passed("domain early release, local cancellation and focus loss before commit cost nothing");

        foreach (float invalidRadius in new[] { 0f, -1f, float.NaN, float.PositiveInfinity })
        {
            var bad = Confirmed();
            bad.WorldStep(1811, true, origin, Empty, invalidRadius);
            Check(bad.Domain == null && bad.CanStart && bad.Shots == 0 && bad.Energy == 1);
        }
        Passed("invalid domain radius never creates a field or consumes energy");

        var live = Confirmed();
        live.Accept(expand, 1811, -Vector2.UnitX);
        live.WorldStep(1812, true, origin, Empty, 800);
        var field = live.Domain;
        Check(field != null && field.Ticks == 0 && field.Center == origin && field.Freezing && !field.Finished);
        Check(!live.Busy && live.Stage == CastStage.Idle && !live.Listens && !live.Focusing);
        Check(live.Energy == 0 && live.Shots == 1 && !live.CanStart);
        Check(live.Flight == null && live.Purple == null && live.Blue == null);
        Check(field.Covers(origin + Vector2.UnitX * 108) && !field.Covers(origin + Vector2.UnitX * 109));
        Passed("domain commits once at the cast point and immediately releases input focus");

        for (int tick = 1; tick <= 276; ++tick)
        {
            long now = 1812 + tick * 1000 / 60;
            Check(!live.CanStart && !live.Begin(now, PracticeSkill.Red));
            live.WorldStep(now, true, origin + new Vector2(3 * tick, -tick), Empty);
            Check(field.Center == origin && field.Ticks == tick && field.Freezing == (tick < 240));
            Check(field.Radius == 800 && field.Covers(origin) == field.Freezing);
            Check(!field.Covers(origin + Vector2.UnitY * 801));
            Check(field.Covers(origin + Vector2.UnitY * 800) == (tick >= 14 && tick < 240));
            Check(live.Shots == 1 && live.Stage == CastStage.Idle);
            if (tick < 276) Check(live.Domain == field && !field.Finished && live.Energy < 1);
        }
        Check(field.Finished && !field.Freezing && live.Domain == null && live.Energy == 1 && live.CanStart);
        Passed("domain stays fixed, unfreezes at tick 240 and finishes with full energy at tick 276");

        var leaving = Confirmed();
        leaving.WorldStep(1811, true, origin, Empty);
        Check(leaving.Domain.Freezing);
        leaving.Clear();
        Check(leaving.Domain == null && leaving.CanStart && leaving.Energy == 1 && leaving.Shots == 0);
        Check(leaving.Begin(1812, PracticeSkill.Red));
        Passed("clearing the world removes a live domain immediately and restores a clean trial");
    }
}
