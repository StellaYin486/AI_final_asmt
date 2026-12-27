using System.Numerics;
using FocusProbe;

internal static partial class Program
{
    private static void LiveCases()
    {
        var trial = new PracticeTrial();
        var origin = new Vector2(390, 240);
        long time = 40_000;
        int shots = 0;

        void Lock(PracticeSkill skill)
        {
            Check(trial.CanStart && trial.BeginLive(time));
            Check(!trial.BeginLive(time + 1) && trial.CurrentSkill == null);
            trial.Accept(Ready, time + 10, default);
            Check(trial.CurrentSkill == null && trial.Stage == CastStage.Ready);
            time += 400;
            trial.Accept(new CastEvent("LOCK", 300, Skill: skill), time, default);
            Check(trial.Stage == CastStage.Charging && trial.CurrentSkill == skill);
            Check(!trial.BeginLive(time) && !trial.Begin(time, PracticeSkill.Red));
        }

        // No skill selection or per-spell reset between successive G presses.
        foreach (PracticeSkill skill in new[] { PracticeSkill.Void, PracticeSkill.Purple,
                                               PracticeSkill.Red, PracticeSkill.Blue })
        {
            Lock(skill);
            int held = skill == PracticeSkill.Void ? DomainField.HoldMs : 420;
            time += held;
            trial.Accept(new CastEvent("CAST", 300 + held, held, skill), time, -Vector2.UnitX);
            Check(trial.Stage == CastStage.Pending && trial.CurrentSkill == skill);
            Check(trial.Shots == shots && !trial.BeginLive(time));
            trial.WorldStep(++time, true, origin, Empty);
            Check(trial.Shots == ++shots && trial.CurrentSkill == skill && trial.Energy == 1);
            Check((trial.Flight != null) == (skill == PracticeSkill.Red));
            Check((trial.Purple != null) == (skill == PracticeSkill.Purple));
            Check((trial.Domain != null) == (skill == PracticeSkill.Void));
            Check((trial.Blue != null) == (skill == PracticeSkill.Blue));
            if (skill == PracticeSkill.Blue)
            {
                Check(trial.Blue.Active && trial.Blue.Center.X == origin.X - BlueControl.Offset);
                trial.Accept(new CastEvent("AXIS", 760, Skill: skill, Axis: -500, Tracked: true),
                             time += 40, default);
                Check(trial.Blue.Axis(time) == -.5f && !trial.BeginLive(time));
                trial.Accept(new CastEvent("END", 800, Skill: skill), time += 40, default);
                Check(!trial.Blue.Active && !trial.Listens);
            }
            if (skill == PracticeSkill.Purple) Check(!trial.Purple.Full && trial.Purple.Direction == -Vector2.UnitX);
            if (skill == PracticeSkill.Void) Check(trial.Domain.Center == origin);

            for (int tick = 0; trial.CurrentSkill.HasValue; tick++)
            {
                Check(tick < 300 && trial.CurrentSkill == skill && trial.CanStartLive);
                trial.WorldStep(time += 17, true, origin, Empty);
            }
            Check(trial.CanStart && trial.Energy == 1 && trial.Shots == shots);
        }
        Passed("live requests are untyped until lock and accept every skill back-to-back without recharge");

        foreach (string abort in new[] { "CANCEL", "ERROR", "mismatch", "blocked", "expired" })
        {
            Lock(PracticeSkill.Void);
            if (abort == "blocked" || abort == "expired")
                trial.WorldStep(time += abort == "blocked" ? 20 : PracticeTrial.WindowMs,
                                abort != "blocked", origin, Empty);
            else
                trial.Accept(abort == "mismatch" ? Cast : new CastEvent(abort), time += 200, Vector2.UnitX);
            Check(trial.CanStart && trial.CurrentSkill == null && trial.Shots == shots && !trial.Listens);
        }
        Check(trial.BeginLive(time));
        trial.Accept(Ready, time + 10, default);
        trial.WorldStep(time += PracticeTrial.WindowMs, true, origin, Empty);
        Check(trial.CanStart && trial.CurrentSkill == null && !trial.Busy);
        Passed("live abort, wrong skill, blocked input and both deadlines leave no stale gesture");

        var layered = new PracticeTrial();
        void Fire(PracticeSkill skill, Vector2 pos)
        {
            Check(layered.BeginLive(time));
            layered.Accept(Ready, time + 5, default);
            layered.Accept(new CastEvent("LOCK", 300, Skill: skill), time + 320, default);
            int held = skill == PracticeSkill.Void ? 1500 : 200;
            time += 320 + held;
            layered.Accept(new CastEvent("CAST", 300 + held, held, skill), time, Vector2.UnitX);
            layered.WorldStep(++time, true, pos, Empty);
        }
        Fire(PracticeSkill.Void, origin);
        var first = layered.LatestDomain;
        Fire(PracticeSkill.Purple, origin);
        var fissure = layered.Purple;
        Check(layered.BeginLive(time) && layered.CurrentSkill == null);
        layered.Accept(Ready, time + 5, default);
        layered.Accept(new CastEvent("CANCEL"), time += 200, default);
        Check(layered.Effects.Count == 2 && layered.FrozenAt(origin));
        Fire(PracticeSkill.Red, origin);
        Fire(PracticeSkill.Red, origin + Vector2.UnitY);
        Check(layered.Effects.Count == 4 && layered.Shots == 4 && fissure.Ticks == 2);
        Check(layered.Effects[2].Flight != layered.Flight && layered.FrozenAt(origin));
        for (int i = 0; i < 120; ++i) layered.WorldStep(time += 17, true, origin, Empty);
        Check(layered.Impacts == 2 && layered.Effects.Count == 1 && first.Freezing);
        var other = origin + new Vector2(1500, 0);
        Fire(PracticeSkill.Void, other);
        Check(layered.FrozenAt(origin) && layered.FrozenAt(other));
        for (int i = 0; i < 160; ++i) layered.WorldStep(time += 17, true, other, Empty);
        Check(first.Finished && !layered.FrozenAt(origin) && layered.FrozenAt(other));
        Fire(PracticeSkill.Blue, other);
        Check(layered.Blue.Active && !layered.BeginLive(time));
        layered.Accept(new CastEvent("END", 520, Skill: PracticeSkill.Blue), time += 20, default);
        Fire(PracticeSkill.Purple, other);
        Check(layered.Effects.Count == 3 && layered.FrozenAt(other));
        layered.Clear();
        Check(layered.Effects.Count == 0 && layered.LatestDomain == null && !layered.FrozenAt(other));
        Passed("live recast during a field, independent overlapping attacks, cancellation, Blue recovery and cleanup");

        Lock(PracticeSkill.Blue);
        trial.Accept(new CastEvent("CAST", 500, 200, PracticeSkill.Blue), time += 200, Vector2.UnitX);
        trial.WorldStep(++time, true, origin, Empty);
        trial.Clear();
        Check(trial.CurrentSkill == null && trial.Blue == null && trial.CanStart && trial.Shots == 0);
        Check(trial.Begin(time, PracticeSkill.Red));
        trial.Accept(Ready, time + 10, default);
        trial.Accept(new CastEvent("LOCK", 300, Skill: PracticeSkill.Void), time += 300, default);
        Check(trial.CurrentSkill == null && trial.CanStart);
        Check(trial.Begin(time, PracticeSkill.Red));
        trial.Accept(Ready, time + 10, default);
        trial.Accept(Locked, time += 300, default);
        trial.Accept(Cast, time += 200, Vector2.UnitX);
        trial.WorldStep(++time, true, origin, Empty);
        Check(trial.Shots == 1 && trial.Flight != null && trial.Energy == 0);
        Passed("leaving live clears steering and restores restricted legacy replay and recharge");
    }
}
