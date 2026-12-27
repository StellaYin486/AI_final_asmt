using FocusProbe;
using static FocusProbe.MeleePhase;

static void Check(bool condition, string message)
{
    if (!condition) throw new InvalidOperationException(message);
}

static void Pose(MeleeSequence s, MeleePhase phase, int frame, int step = 0, int chain = 0)
{
    Check((s.Phase, s.Frame, s.Step, s.Chain) == (phase, frame, step, chain),
        $"Expected {phase}[{frame}] step {step} chain {chain}, got {s.Phase}[{s.Frame}] step {s.Step} chain {s.Chain}");
}

static void FullTake()
{
    int[] contacts = { 6, 19, 41, 101, 186, 285, 386, 492 };
    int[] cues = { 149, 234, 333, 434 };
    int[] clicks = { 164, 251, 352, 455 };
    var s = new MeleeSequence();
    for (int f = 0; f <= 591; f++)
    {
        s.Tick(f < 57 || clicks.Contains(f));
        Check(s.NeedsHit == contacts.Contains(f), $"Contact at {f}");
        if (s.NeedsHit)
        {
            s.Resolve(true);
            s.Resolve(true); // Duplicate reports must not advance the chain.
            Check(!s.NeedsHit, "Contact should only be consumed once");
        }
        if (f < 13) Pose(s, Basic, f, 1);
        else if (f < 26) Pose(s, Basic, f - 13, 2);
        else if (f < 56) Pose(s, Basic, f - 26, 3);
        else if (f < 101) Pose(s, Basic, f - 56, 4);
        else if (f < 149) Pose(s, Recovery, f - 101, 4);
        else if (f < 591)
        {
            int i = Array.FindLastIndex(cues, n => f >= n);
            if (f < clicks[i])
            {
                Pose(s, Window, f - cues[i], chain: i);
                Check(s.WindowTicks == clicks[i] - cues[i], $"Cue length {i}");
            }
            else if (f < contacts[i + 4]) Pose(s, Chase, f - clicks[i], chain: i);
            else Pose(s, i == 3 ? Finale : Impact, f - contacts[i + 4], chain: i + 1);
        }
        else Pose(s, Idle, 0);
    }
    for (int i = 0; i < 200; i++) { s.Tick(false); Pose(s, Idle, 0); }
}

static MeleeSequence AtCue(int number)
{
    var s = new MeleeSequence();
    for (int f = 0; f <= 149; f++)
    {
        s.Tick(f is 0 or 4 or 18 or 45); // One new click buffered per move.
        if (s.NeedsHit) s.Resolve(false); // Basic whiffs still permit a first flash.
    }
    Pose(s, Window, 0);
    for (int i = 1; i < number; i++)
    {
        s.Tick(true);
        for (int f = 0; f < 40 && !s.NeedsHit; f++) s.Tick(false);
        s.Resolve(true);
        Pose(s, Impact, 0, chain: i);
        for (int f = 0; f < 48; f++) s.Tick(false);
        Pose(s, Window, 0, chain: i);
    }
    return s;
}

static void WindowsAndMisses()
{
    for (int number = 1; number <= 4; number++)
    {
        int length = 13 + 2 * number;
        for (int delay = 0; delay <= length; delay++)
        {
            var s = AtCue(number);
            for (int i = 0; i < delay; i++) s.Tick(false);
            s.Tick(true);
            if (delay == length)
            {
                Pose(s, Basic, 0, 1);
                continue;
            }
            Pose(s, Chase, 0, chain: number - 1);
            for (int f = 0; f < 40 && !s.NeedsHit; f++) s.Tick(false);
            Check(s.NeedsHit, $"Missing contact for chase {number}");
            s.Resolve(false);
            s.Resolve(true);
            for (int f = 0; f < 120; f++) { s.Tick(false); Pose(s, Idle, 0); }
        }
    }
}

static void OrdinaryAttacks()
{
    var single = new MeleeSequence();
    for (int i = 0; i < 90; i++)
    {
        single.Tick(i == 0);
        if (single.NeedsHit) single.Resolve(true);
        if (i >= 13) Pose(single, Idle, 0);
    }
    var held = new MeleeSequence();
    for (int i = 0; i < 468; i++)
    {
        held.Tick(true);
        if (held.NeedsHit) held.Resolve(true);
        Check(held.Phase is Basic or Recovery, "Holding should never open a window");
        if (i % 117 == 0) Pose(held, Basic, 0, 1);
    }
    foreach (int early in new[] { 101, 102, 110, 117, 129, 148 })
    {
        var s = new MeleeSequence();
        for (int i = 0; i <= Math.Max(early, 117); i++)
        {
            s.Tick(i < 70 || i == early);
            if (s.NeedsHit) s.Resolve(true);
        }
        Pose(s, Basic, 0, 1);
    }
    var released = new MeleeSequence();
    for (int i = 0; i <= 149; i++)
    {
        released.Tick(i < 110);
        if (released.NeedsHit) released.Resolve(true);
    }
    Pose(released, Window, 0);
}

static void CueDiagnostics()
{
    foreach (int release in new[] { 57, 81, 101, 116, 117, 118, 162 })
    {
        var s = new MeleeSequence();
        for (int i = 0; i <= 149; i++)
        {
            s.Tick(i < release);
            if (s.NeedsHit) s.Resolve(true);
        }
        if (release <= 117)
        {
            Pose(s, Window, 0);
            Check(s.Feedback == CueFeedback.None, "Release reported as hold");
            for (int i = 0; i < 15; i++) s.Tick(false);
            Check(s.Feedback == CueFeedback.Expired, "Missing expiry feedback");
            for (int i = 0; i < 90; i++) s.Tick(false);
            Check(s.Feedback == CueFeedback.None, "Stale expiry feedback");
        }
        else Check(s.Feedback == CueFeedback.Held, "Uninterrupted hold not reported");
    }
    foreach (int click in new[] { 101, 103, 116, 117, 130, 149 })
    {
        var s = new MeleeSequence();
        for (int i = 0; i <= Math.Max(click, 117); i++)
        {
            s.Tick(i < 75 || i == click);
            if (s.NeedsHit) s.Resolve(true);
            if (i == click && i < 117) Check(s.EarlyPress, "Early click still says wait");
        }
        Pose(s, Basic, 0, 1);
        Check(s.Feedback == CueFeedback.Early, "Early tap mistaken for hold");
        s.Interrupt();
        Check(s.Feedback == CueFeedback.None, "Stale feedback after interruption");
    }

    var hover = new MeleeSequence();
    for (int i = 0; i <= 149; i++)
    {
        hover.Tick(i < 90, overUI: i >= 120);
        if (hover.NeedsHit) hover.Resolve(true);
    }
    Pose(hover, Window, 0);
    hover.Tick(true, overUI: true);
    hover.Tick(true);
    Pose(hover, Window, 2);
    hover.Tick(false);
    hover.Tick(true);
    Pose(hover, Chase, 0);
}

static void NoHeldFlash()
{
    var s = AtCue(1);
    s.Tick(true);
    for (int f = 1; f <= 22; f++) s.Tick(true);
    s.Resolve(true);
    for (int f = 0; f < 48; f++) s.Tick(true);
    Pose(s, Window, 0, chain: 1);
    for (int i = 0; i < 17; i++) s.Tick(true);
    Pose(s, Idle, 0);
    s.Tick(false);
    s.Tick(true);
    Pose(s, Basic, 0, 1);
}

// Exercise the same object across multiple combos. A tap in recovery from
// Black Flash must not auto-trigger a follow-up when the next cue appears.
static void RepeatPractice()
{
    var s = new MeleeSequence();
    for (int pass = 0; pass < 12; pass++)
    {
        for (int i = 0; i <= 149; i++)
        {
            s.Tick(i < 65);
            if (s.NeedsHit) s.Resolve(true);
        }
        for (int hit = 0; hit < 4; hit++)
        {
            Pose(s, Window, 0, chain: hit);
            int wait = pass % 2 == 0 ? 0 : s.WindowTicks - 1;
            for (int i = 0; i < wait; i++) s.Tick(false);
            s.Tick(true);
            Pose(s, Chase, 0, chain: hit);
            for (int i = 0; i < 40 && !s.NeedsHit; i++) s.Tick(false);
            Check(s.NeedsHit, "Missing hit on repeat combo");
            s.Resolve(true);
            if (hit < 3)
            {
                for (int i = 0; i < 48; i++) s.Tick(i is 12 or 43);
            }
        }
        Pose(s, Finale, 0, chain: 4);
        for (int i = 0; i < 99; i++) s.Tick(i == 88);
        Pose(s, Idle, 0);
        Check(!s.NeedsHit, "Contact leaked into next combo");
    }
}

static void Interruptions()
{
    // Include ticks on which the collision resolver has yet to run.
    foreach (int stop in new[] { 6, 33, 97, 101, 120, 149, 169, 186, 189, 234, 455, 492, 515, 590 })
    {
        var s = new MeleeSequence();
        for (int f = 0; f <= stop; f++)
        {
            s.Tick(f < 60 || f is 164 or 251 or 352 or 455);
            if (f < stop && s.NeedsHit) s.Resolve(true);
        }
        s.Interrupt();
        s.Resolve(true);
        Check(!s.NeedsHit, "Stale hit after interruption");
        for (int i = 0; i < 80; i++) { s.Tick(true); Pose(s, Idle, 0); }
        s.Tick(false);
        s.Tick(true);
        Pose(s, Basic, 0, 1);
    }
    var stale = AtCue(1);
    stale.Tick(true);
    for (int i = 0; i < 23; i++) stale.Tick(false);
    stale.Resolve(true);
    Pose(stale, Idle, 0);
}

FullTake();
OrdinaryAttacks();
WindowsAndMisses();
CueDiagnostics();
NoHeldFlash();
RepeatPractice();
Interruptions();
Console.WriteLine("PASS melee sequence: 591 poses, 8 contacts, 72 legal cue ticks, hold, buffer, misses, interruptions, finale and 12 consecutive combos. Held, Early, Expired and UI hover checked.");
