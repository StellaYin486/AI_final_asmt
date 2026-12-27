using System.Numerics;
using FocusProbe;

internal static partial class Program
{
    private static void PurpleCases()
    {
        const PracticeSkill purple = PracticeSkill.Purple;
        var origin = new Vector2(1200, 240);
        var start = origin - Vector2.UnitX * PurpleFlight.Muzzle;

        PracticeTrial LockPurple()
        {
            var t = new PracticeTrial();
            Check(t.Begin(0, purple));
            t.Accept(Ready, 5, default);
            t.Accept(new CastEvent("LOCK", 300, Skill: purple), 300, default);
            Check(t.Stage == CastStage.Charging && t.Skill == purple && t.Focusing);
            Check(t.Glow(300) == 0 && Math.Abs(t.Glow(610) - .5f) < .0001f && t.Glow(920) == 1);
            return t;
        }

        static Contact NoWallCheck(Vector2 _) => throw new Exception("Purple queried red collision rules");

        PracticeTrial Fire(int charge, int confirmationDelay = 0)
        {
            var t = LockPurple();
            int confirmed = 300 + charge + confirmationDelay;
            t.Accept(new CastEvent("CAST", confirmed, charge, purple), confirmed, new Vector2(-8, 0));
            Check(t.Stage == CastStage.Pending && t.Energy == 1 && t.Purple == null);
            t.WorldStep(confirmed + 1, true, origin, NoWallCheck);
            Check(t.Purple?.ChargeMs == charge && t.Flight == null && t.Shots == 1 && t.Energy == 0);
            return t;
        }

        var zero = Fire(0).Purple;
        var half = Fire(310).Purple;
        var early = Fire(619, 67).Purple; // motion confirmed 686 ms after lock
        var full = Fire(620).Purple;
        var longHold = Fire(3999).Purple;
        Check(!zero.Full && !half.Full && !early.Full && full.Full && longHold.Full);
        Check(zero.Ratio == 0 && half.Ratio == .5f && early.Ratio < 1 && longHold.Ratio == 1);
        Check(zero.Radius < half.Radius && half.Radius < early.Radius && early.Radius < full.Radius);
        Check(Math.Abs(full.Radius * 2 - 42 * 2.2f) < .001f && longHold.Radius == full.Radius);
        Check(zero.Strength < half.Strength && half.Strength < early.Strength && early.Strength < full.Strength);
        Check(full.Strength == 1 && longHold.Strength == 1);
        Passed("purple charges 0/310/619/620/3999 ms, confirmation time never upgrades an early release");

        foreach (var skill in new[] { PracticeSkill.Red, purple })
        {
            var other = skill == purple ? PracticeSkill.Red : purple;
            var restricted = new PracticeTrial();
            Check(restricted.Begin(0, skill));
            restricted.Accept(Ready, 5, default);
            restricted.Accept(new CastEvent("LOCK", 300, Skill: other), 300, default);
            Check(!restricted.Busy);
            NoLaunch(restricted);
            var mixed = skill == purple ? LockPurple() : Charging();
            mixed.Accept(new CastEvent("CAST", 500, 200, other), 500, Vector2.UnitX);
            NoLaunch(mixed);
        }
        Passed("both practice ranges reject the other skill, mixed lock and cast never launch");

        var aborted = LockPurple();
        aborted.Accept(new CastEvent("CANCEL"), 400, default);
        aborted.Accept(new CastEvent("CAST", 500, 200, purple), 500, Vector2.UnitX);
        NoLaunch(aborted);
        var pending = LockPurple();
        pending.Accept(new CastEvent("CAST", 500, 200, purple), 500, Vector2.UnitX);
        pending.Cancel();
        NoLaunch(pending);
        Passed("purple cancellation after lock or before commit consumes no energy");

        var trial = Fire(620);
        var orb = trial.Purple;
        Check(orb.Start == start && orb.Direction == -Vector2.UnitX && orb.Ticks == 0);
        void Advance(int until)
        {
            for (int tick = orb.Ticks + 1; tick <= until; ++tick)
            {
                Check(!trial.CanStart && trial.Energy < 1);
                trial.WorldStep(921 + tick * 17, true, origin + new Vector2(tick * 5, tick * 2), NoWallCheck);
                Check(orb.Ticks == tick && orb.Start == start && trial.Shots == 1);
            }
        }
        Advance(27);
        Check(orb.Center == start - Vector2.UnitX * 360 && orb.OpeningAt(361) == 0);
        Check(orb.TryContact(1, start - Vector2.UnitX * 160, Vector2.One));
        Advance(53);
        Check(orb.Distance < 720);
        Advance(54);
        Check(orb.Age == .9f && orb.Center == start - Vector2.UnitX * 720 && orb.Distance == 720);
        Passed("purple and trail fixed in world space during player movement, 720 pixels in 54 ticks");

        Advance(66);
        Check(orb.Distance == 720 && orb.OpeningAt(0) == 0 && orb.OpeningAt(720) == 1);
        Check(!orb.TryContact(2, start, Vector2.One) && orb.TryContact(2, orb.Center, Vector2.One));
        Check(!orb.TryContact(3, orb.Center + Vector2.UnitY * 30, Vector2.One)); // no lingering ball
        Passed("purple closes from the start while the last segment still affects targets");

        Advance(PurpleFlight.Lifetime);
        Check(orb.Finished && orb.OpeningAt(720) == 0 && !orb.TryContact(4, orb.Center, Vector2.One));
        Check(trial.CanStart && trial.Energy == 1 && trial.Purple == null && trial.Impacts == 0);
        var leaving = Fire(310);
        leaving.Clear();
        NoLaunch(leaving, 1000);
        Check(leaving.Purple == null && leaving.Begin(1001, PracticeSkill.Red));
        Passed("purple energy returns on final closure, leaving mid-flight clears effects and counters");

        var pulse = Fire(620).Purple;
        for (int tick = 0; tick <= 24; ++tick)
        {
            // First the ball covers the target, then both shapes, then only the fissure.
            Check(pulse.TryContact(7, start, Vector2.One) == (tick % 12 == 0));
            Check(!pulse.TryContact(7, start, Vector2.One));
            if (tick == 2)
            {
                Check(pulse.Distance < pulse.Radius && pulse.OpeningAt(0) > 0);
                Check(pulse.TryContact(8, start, Vector2.One));
            }
            pulse.Step();
        }
        Check(pulse.Contacts == 4);
        Passed("purple ball and fissure share a 12-tick interval independently for each target");
    }
}
