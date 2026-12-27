using System.Numerics;
using FocusProbe;

internal static partial class Program
{
    private static void BlueCases()
    {
        const PracticeSkill blue = PracticeSkill.Blue;
        // Capture timestamps and local monotonic time deliberately use different origins.
        const int cast = 500;
        const long now = 80500;
        var player = new Vector2(750, 425);
        var moved = new Vector2(2000, 70);
        static Contact NoHit(Vector2 _) => throw new Exception("Blue queried red collision rules");

        PracticeTrial Open(bool commit = true)
        {
            var t = new PracticeTrial();
            Check(t.Begin(now - cast, blue));
            t.Accept(new CastEvent("READY"), now - 490, default);
            t.Accept(new CastEvent("LOCK", 300, Skill: blue), now - 200, default);
            t.Accept(new CastEvent("CAST", cast, 200, blue), now, Vector2.UnitX);
            Check(t.Stage == CastStage.Pending && !t.Focusing && t.Listens && t.Blue != null);
            Check(!t.Blue.Launched && t.Energy == 1 && t.Shots == 0);
            if (commit)
            {
                t.WorldStep(now + 1, true, player, NoHit);
                Check(t.Blue.Active && t.Stage == CastStage.Controlling && !t.Focusing && t.Listens);
                Check(t.Shots == 1 && t.Energy == 0 && !t.CanStart);
            }
            return t;
        }

        void Axis(PracticeTrial t, int elapsed, int value, bool tracked = true, int lag = 0) =>
            t.Accept(new CastEvent("AXIS", cast + elapsed, Skill: blue, Axis: value, Tracked: tracked),
                     now + elapsed + lag, default);

        var pending = Open(false);
        Axis(pending, 4, 500);
        pending.Cancel(); // loss of window focus before the next world step
        pending.WorldStep(now + 5, true, player, NoHit);
        Check(pending.CanStart && pending.Shots == 0 && pending.Energy == 1 && pending.Blue == null);
        Check(!pending.Listens && !pending.Focusing);
        Passed("blue local abort after CAST before world commit discards queued axis and costs nothing");

        var steer = Open();
        var ball = steer.Blue;
        var initial = player + new Vector2(160, -40);
        Check(ball.Center == initial);
        Axis(steer, 16, -1000);
        steer.WorldStep(now + 17, true, moved, NoHit);
        Check(Math.Abs(ball.Center.X - (initial.X - 3.9f)) < .001f && ball.Center.Y == initial.Y);
        Axis(steer, 32, 500);
        steer.WorldStep(now + 34, true, -moved, NoHit);
        Check(Math.Abs(ball.Center.X - (initial.X - 1.95f)) < .001f && ball.Center.Y == initial.Y);
        var stop = ball.Center;
        Axis(steer, 49, 0);
        steer.WorldStep(now + 51, true, player, NoHit);
        Check(ball.Center == stop && ball.Active && ball.Tracked(now + 51) && ball.Axis(now + 51) == 0);
        Passed("blue signed speed and tracked neutral keep the ball in world coordinates as the player moves");

        var silent = Open();
        Axis(silent, 10, 1000);
        silent.WorldStep(now + 20, true, moved, NoHit);
        stop = silent.Blue.Center;
        Check(silent.Blue.Axis(now + 134) == 1 && silent.Blue.Tracked(now + 134));
        silent.WorldStep(now + 135, true, moved, NoHit);
        Check(silent.Blue.Active && silent.Blue.Center == stop);
        Check(silent.Blue.Axis(now + 135) == 0 && !silent.Blue.Tracked(now + 135));
        Axis(silent, 30, 1000, lag: 125); // late frame cannot refresh the deadline
        silent.WorldStep(now + 339, true, moved, NoHit);
        Check(silent.Blue.Active && silent.Blue.Center == stop);
        silent.WorldStep(now + 340, true, moved, NoHit);
        Check(!silent.Blue.Active && !silent.Listens && silent.Blue.Center == stop);
        Passed("blue silent stream stops movement at 125 ms and control at 330 ms despite a stale frame");

        var loss = Open();
        Axis(loss, 10, 1000);
        loss.WorldStep(now + 17, true, player, NoHit);
        stop = loss.Blue.Center;
        Axis(loss, 20, 0, false);
        loss.WorldStep(now + 34, true, moved, NoHit);
        Check(!loss.Blue.Tracked(now + 34) && loss.Blue.Center == stop && loss.Blue.Active);
        Axis(loss, 180, -1000);
        loss.WorldStep(now + 185, true, moved, NoHit);
        Check(loss.Blue.Tracked(now + 185) && loss.Blue.Center.X < stop.X);
        foreach (int ms in new[] { 200, 300, 400, 500, 529 }) Axis(loss, ms, 0, false);
        Check(loss.Blue.Active && !loss.Expired(now + 529));
        loss.WorldStep(now + 530, true, moved, NoHit);
        Check(!loss.Blue.Active && !loss.Busy && !loss.Listens);
        Passed("blue recovers from brief loss but repeated lost frames never extend the 330 ms grace period");

        // The reader saw every frame while the main thread was busy. Only
        // the current axis can move the ball, once per resumed world tick.
        var hitch = Open();
        var newest = new CastEvent("AXIS",cast + 400,Skill:blue,Axis:-1000,Tracked:true);
        Check(hitch.Expired(now+417));
        Check(hitch.Blue.Resume(newest,now+417,now+33,now+402,cast+33));
        Check(!hitch.Expired(now+417));
        hitch.WorldStep(now+417,true,moved,NoHit);
        Check(Math.Abs(hitch.Blue.Center.X-(initial.X-3.9f))<.001f && hitch.Blue.Active);
        Check(hitch.Blue.Axis(now+527)==0 && hitch.Expired(now+732));
        Passed("blue resumes at most one world step from one fresh sample after a 417 ms render hitch");

        Check(!Open().Blue.Resume(newest,now+417,now+125,now+402,cast+33));
        Check(!Open().Blue.Resume(newest,now+417,now+33,now+402,cast+125));
        Check(!Open().Blue.Resume(newest,now+527,now+33,now+402,cast+33));
        Check(!Open().Blue.Resume(newest,now+417,now+33,now+418,cast+33));
        Check(!Open().Blue.Resume(newest with { Tracked=false,Axis=0 },now+417,now+33,now+402,cast+33));
        Check(!Open().Blue.Resume(newest with { TimeMs=cast+11995 },now+12000,now+33,now+11998,cast+33));
        Check(!Open(false).Blue.Resume(newest,now+417,now+33,now+402,cast+33));
        var lost=Open();
        Axis(lost,10,0,false);
        Check(!lost.Blue.Resume(newest,now+417,now+33,now+402,cast+33));
        var aborted=Open();
        aborted.Cancel();
        Check(!aborted.Blue.Resume(newest,now+417,now+33,now+402,cast+33));
        Passed("blue never revives old, silent, lost, pending, expired or interrupted input");

        var sustained = Open();
        for (int tick = 1; tick < 720; ++tick)
        {
            int elapsed = tick * 1000 / 60;
            if (tick % 3 == 0) Axis(sustained, elapsed, 0);
            sustained.WorldStep(now + elapsed, true, moved, NoHit);
            Check(sustained.Blue.Active && sustained.Listens && !sustained.Focusing && sustained.Energy == 0);
        }
        Check(!sustained.Expired(now + 11999) && sustained.Expired(now + 12000));
        sustained.WorldStep(now + 12000, true, moved, NoHit);
        Check(!sustained.Blue.Active && !sustained.Listens && sustained.Shots == 1);
        Passed("blue continuous input survives 4 s and stops exactly 12 s after CAST");

        foreach (string reason in new[] { "END", "ERROR", "focus" })
        {
            var trial = Open();
            Axis(trial, 10, 1000);
            if (reason == "focus") trial.WorldStep(now + 11, false, moved, NoHit);
            else trial.Accept(new CastEvent(reason, cast + 11, Skill: blue), now + 11, default);
            Check(!trial.Blue.Active && !trial.Listens && !trial.Busy && trial.Blue.Axis(now + 11) == 0);
            Check(trial.Blue.Center == initial && !trial.CanStart);
        }
        Passed("blue END, disconnection and focus loss revoke control immediately");

        var closing = Open();
        ball = closing.Blue;
        closing.Accept(new CastEvent("END", cast + 5, Skill: blue), now + 5, default);
        Check(ball.Closing == 0 && closing.Energy == 0);
        for (int tick = 1; tick <= 12 + 90; ++tick)
        {
            Check(!closing.CanStart);
            closing.WorldStep(now + 5 + tick * 17, true, moved, NoHit);
            Check(ball.Closing == Math.Min(tick, 12) && ball.Center == initial);
            Check((closing.Blue == null) == (tick >= 12));
            Check(Math.Abs(closing.Energy - Math.Max(0, tick - 12) / 90f) < .0001f);
        }
        Check(closing.CanStart && closing.Energy == 1 && closing.Shots == 1);
        closing.Clear();
        Check(closing.Begin(now + 2000, PracticeSkill.Red));
        Passed("blue visual closes in 12 world ticks, then energy recovers in another 90 ticks");
    }
}
