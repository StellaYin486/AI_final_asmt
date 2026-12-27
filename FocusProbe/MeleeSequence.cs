namespace FocusProbe;

internal enum MeleePhase { Idle, Basic, Recovery, Window, Chase, Impact, Finale }
internal enum CueFeedback { None, Held, Early, Expired }

// One Tick per world update. The caller resolves any contact before drawing.
// Frame is the zero-based pose to display, so the next input sees the pose
// already on screen. A press after the final blue frame is still in time.
internal sealed class MeleeSequence
{
    internal const int RecoveryTicks = 48;
    private const int RestartTick = 16;
    private const int FinaleTicks = 99;
    private static readonly int[] BasicLengths = { 13, 13, 30, 45 };
    private static readonly int[] BasicContacts = { 6, 6, 15 };
    private static readonly int[] ChaseLengths = { 22, 34, 34, 37 };

    internal MeleePhase Phase { get; private set; }
    internal int Step { get; private set; }
    internal int Frame { get; private set; }
    internal int Chain { get; private set; }
    internal int WindowTicks => Phase == MeleePhase.Window ? 15 + 2 * Chain : 0;
    internal bool NeedsHit { get; private set; }
    internal bool ButtonDown => wasDown;
    internal bool EarlyPress => Phase == MeleePhase.Recovery && queued;
    internal CueFeedback Feedback { get; private set; }
    private int feedbackTicks;
    private bool wasDown, queued, uiPress;

    private void FeedbackFor(CueFeedback result)
    {
        Feedback = result;
        feedbackTicks = result == CueFeedback.None ? 0 : 90;
    }

    private void Enter(MeleePhase phase, int step = 0)
    {
        Phase = phase;
        Frame = 0;
        Step = step;
        queued = false;
        if (step == 4) FeedbackFor(CueFeedback.None);
        if (phase == MeleePhase.Idle) Chain = 0;
    }

    internal void Interrupt()
    {
        Enter(MeleePhase.Idle);
        FeedbackFor(CueFeedback.None);
        NeedsHit = false;
        wasDown = true; // The next press requires an observed release.
    }

    internal void Tick(bool down, bool overUI = false)
    {
        // Hovering a menu cannot cancel an in-progress attack. A click
        // over the UI stays consumed even when dragged back onto the field.
        uiPress = down && (overUI || uiPress);
        down &= !uiPress;
        // Never apply a stale contact to a later target.
        if (NeedsHit) Resolve(false);
        if (feedbackTicks > 0 && --feedbackTicks == 0) Feedback = CueFeedback.None;
        bool pressed = down && !wasDown;
        wasDown = down;
        switch (Phase)
        {
            case MeleePhase.Idle:
                if (pressed) Enter(MeleePhase.Basic, 1);
                break;

            case MeleePhase.Basic:
                if (Step < 4) queued |= pressed;
                if (++Frame == BasicLengths[Step - 1])
                {
                    if (Step == 4)
                    {
                        Enter(MeleePhase.Recovery, 4);
                        NeedsHit = true;
                        queued = pressed;
                    }
                    else if (down || queued) Enter(MeleePhase.Basic, Step + 1);
                    else Enter(MeleePhase.Idle);
                }
                else if (Step < 4 && Frame == BasicContacts[Step - 1])
                    NeedsHit = true;
                break;

            case MeleePhase.Recovery:
                // A tap before the cue queues a normal punch. Holding through
                // the restart pose also chains a punch without a blue window.
                queued |= pressed;
                Frame++;
                if (Frame >= RestartTick && (queued || down))
                {
                    // A new press and an unbroken hold both start a punch,
                    // but require different guidance on the next attempt.
                    FeedbackFor(queued ? CueFeedback.Early : CueFeedback.Held);
                    Enter(MeleePhase.Basic, 1);
                }
                else if (Frame == RecoveryTicks) Enter(MeleePhase.Window);
                break;

            case MeleePhase.Window:
                if (pressed) Enter(MeleePhase.Chase);
                else if (++Frame == WindowTicks)
                {
                    FeedbackFor(CueFeedback.Expired);
                    Enter(MeleePhase.Idle);
                }
                break;

            case MeleePhase.Chase:
                NeedsHit = ++Frame == ChaseLengths[Chain];
                break;

            case MeleePhase.Impact:
                if (++Frame == RecoveryTicks) Enter(MeleePhase.Window);
                break;

            case MeleePhase.Finale:
                if (++Frame == FinaleTicks) Enter(MeleePhase.Idle);
                break;
        }
    }

    internal void Resolve(bool hit)
    {
        if (!NeedsHit) return;
        NeedsHit = false;
        // The 4A explosion opens the first opportunity even on a whiff.
        // Only a connected flash grants a mark and the next chase.
        if (Phase != MeleePhase.Chase) return;
        if (!hit) Enter(MeleePhase.Idle);
        else Enter(++Chain == ChaseLengths.Length ? MeleePhase.Finale : MeleePhase.Impact);
    }
}
