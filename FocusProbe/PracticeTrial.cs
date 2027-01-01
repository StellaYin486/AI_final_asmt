using System;
using System.Collections.Generic;
using System.Numerics;

namespace FocusProbe;

internal enum CastStage { Idle, Connecting, Ready, Charging, Pending, Controlling }
internal enum Contact { None, Wall, Enemy, Range }

// An effect has a world lifetime independent of the request that launched it.
// It owns no input, socket or player pose. Only one Blue can still be steered.
internal sealed class PracticeEffect
{
    internal RedFlight Flight;
    internal PurpleFlight Purple;
    internal BlueControl Blue;
    internal DomainField Domain;
    internal bool Present => Flight != null || Purple != null || Blue != null || Domain != null;

    internal bool Advance(long now, Func<Vector2, Contact> contact)
    {
        bool hit = false;
        if (Domain != null)
        {
            Domain.Step();
            if (Domain.Finished) Domain = null;
        }
        if (Blue?.Launched == true)
        {
            Blue.Step(now);
            if (Blue.Finished) Blue = null;
        }
        if (Purple != null)
        {
            Purple.Step();
            if (Purple.Finished) Purple = null;
        }
        if (Flight != null)
        {
            hit = Flight.Step(contact);
            if (Flight.Finished) Flight = null;
        }
        return hit;
    }
}

// Only called on the main thread. Times here are local monotonic milliseconds.
// A queued release consumes nothing until a valid full world update accepts it.
internal sealed class PracticeTrial
{
    internal const int WindowMs = 4000, FullMs = 1120, RechargeTicks = 90;
    private const int CommitMs = 250;
    private long began, locked, deadline;
    private int sourceLockMs;
    private Vector2 direction;
    private int chargeMs;
    private PracticeSkill? expectedSkill;
    private bool live;
    private int recharge;
    private int rechargeLength = RechargeTicks;
    internal CastStage Stage { get; private set; }
    internal PracticeSkill Skill { get; private set; }
    private PracticeEffect current = new();
    private readonly List<PracticeEffect> effects = new();
    internal IReadOnlyList<PracticeEffect> Effects => effects;
    internal RedFlight Flight => current.Flight;
    internal PurpleFlight Purple => current.Purple;
    internal BlueControl Blue => current.Blue;
    internal DomainField Domain => current.Domain;
    internal DomainField LatestDomain
    {
        get
        {
            for (int i = effects.Count - 1; i >= 0; i--)
                if (effects[i].Domain != null) return effects[i].Domain;
            return null;
        }
    }
    internal bool FrozenAt(Vector2 point)
    {
        for (int i = 0; i < effects.Count; i++)
            if (effects[i].Domain?.Covers(point) == true) return true;
        return false;
    }
    internal int Shots { get; private set; }
    internal int Impacts { get; private set; }
    internal bool Focusing => Stage is CastStage.Connecting or CastStage.Ready or CastStage.Charging;
    internal bool Busy => Stage != CastStage.Idle;
    // Keep the accepted skill visible throughout its world effect. A new
    // request is untyped until LOCK, even if an earlier spell was cast.
    internal PracticeSkill? CurrentSkill => Stage is CastStage.Charging or CastStage.Pending
        || Flight != null || Purple != null || Blue != null || Domain != null ? Skill : null;
    internal float Energy => 1f - recharge / (float)rechargeLength;
    internal bool CanStart => !Busy && effects.Count == 0 && recharge == 0;
    internal bool CanStartLive => !Busy && recharge == 0 && (live || effects.Count == 0);
    internal bool Listens => Focusing || Stage == CastStage.Controlling ||
        (Stage == CastStage.Pending && Blue != null);
    internal bool Expired(long now) => Busy && (now >= deadline || (Blue?.Expired(now) ?? false));
    internal float Remaining(long now) => Math.Clamp((deadline - now) / (float)WindowMs, 0f, 1f);
    internal float Seconds(long now) => Stage == CastStage.Charging ? Math.Max(0, now - locked) * 0.001f : 0f;
    internal float Glow(long now) => Math.Clamp(Seconds(now) * 1000f /
        (Skill == PracticeSkill.Purple ? PurpleFlight.FullMs :
            Skill == PracticeSkill.Void ? DomainField.HoldMs : FullMs), 0f, 1f);

    internal bool Begin(long now, PracticeSkill? restrictTo = null) => Start(now, restrictTo, false);
    internal bool BeginLive(long now) => Start(now, null, true);

    // A passive subscription is never a pending action. Only after receiving
    // a fresh LOCK does it acquire the character's combat input.
    internal bool LockFromWatch(CastEvent e, long arrival, long now)
    {
        if (e.Kind != "LOCK" || e.TimeMs != 0 || now < arrival || now-arrival > 180 ||
            !Enum.IsDefined(e.Skill) || !BeginLive(arrival)) return false;
        Accept(new CastEvent("READY"), arrival, default);
        Accept(e, now, default);
        return Stage == CastStage.Charging;
    }

    private bool Start(long now, PracticeSkill? restrictTo, bool liveInput)
    {
        if (!(liveInput ? CanStartLive : CanStart)) return false;
        if (current.Present) current = new PracticeEffect();
        live = liveInput;
        began = now;
        expectedSkill = restrictTo;
        deadline = now + WindowMs;
        Stage = CastStage.Connecting;
        return true;
    }

    internal void Cancel()
    {
        if (Blue != null)
        {
            if (Blue.Launched) Blue.Stop();
            else current.Blue = null;
        }
        Stage = CastStage.Idle;
        direction = default;
        chargeMs = 0;
        expectedSkill = null;
    }

    internal void Clear()
    {
        Cancel();
        current = new PracticeEffect();
        effects.Clear();
        live = false;
        recharge = Shots = Impacts = 0;
    }

    internal void Accept(CastEvent e, long now, Vector2 aim)
    {
        if (!Busy || Expired(now)) { Cancel(); return; }
        // The transport stops at the first terminal message. Defensive checks
        // keep duplicate input from mutating a pending aim or creating a shot.
        if (Stage == CastStage.Pending && e.Kind == "CAST") return;
        switch (e.Kind)
        {
            case "READY" when Stage == CastStage.Connecting:
                Stage = CastStage.Ready;
                return;
            case "LOCK" when Stage == CastStage.Ready && e.TimeMs is >= 0 and < WindowMs
                             && (e.Skill is PracticeSkill.Red or PracticeSkill.Purple or PracticeSkill.Blue or PracticeSkill.Void)
                             && (!expectedSkill.HasValue || expectedSkill == e.Skill)
                             && e.TimeMs <= now - began + 50:
                Stage = CastStage.Charging;
                Skill = e.Skill;
                sourceLockMs = e.TimeMs;
                locked = now;
                deadline = now + WindowMs;
                return;
            case "CAST" when Stage == CastStage.Charging && e.Skill == Skill && e.TimeMs >= sourceLockMs
                             && e.TimeMs - sourceLockMs < WindowMs && e.TimeMs <= now - began + 50
                             && e.ChargeMs >= 0 && e.ChargeMs <= e.TimeMs - sourceLockMs
                             && (Skill != PracticeSkill.Void || e.ChargeMs >= DomainField.HoldMs)
                             && float.IsFinite(aim.LengthSquared()) && aim.LengthSquared() > 0:
                direction = Vector2.Normalize(aim);
                // The sensor timestamps the start of the successful motion.
                // Time spent confirming that motion must not upgrade an early cast.
                chargeMs = e.ChargeMs;
                if (Skill == PracticeSkill.Blue) current.Blue = new BlueControl(e.TimeMs, now);
                Stage = CastStage.Pending;
                deadline = now + CommitMs;
                return;
            case "AXIS" when Blue != null && Blue.Receive(e, now):
                return;
            // END, ERROR, cancellation, or an unexpected message all revoke control.
            default: Cancel(); return;
        }
    }

    internal void WorldStep(long now, bool allowed, Vector2 origin, Func<Vector2, Contact> contact,
                            float domainRadius = 720f)
    {
        if (!allowed || Expired(now)) Cancel();
        if (recharge > 0 && Blue == null) --recharge;
        for (int i = effects.Count - 1; i >= 0; i--)
        {
            if (effects[i].Advance(now, contact)) ++Impacts;
            if (!effects[i].Present) effects.RemoveAt(i);
        }
        if (Stage != CastStage.Pending) return;
        if (allowed && Flight == null && Purple == null && recharge == 0 && float.IsFinite(origin.X) && float.IsFinite(origin.Y))
        {
            if (Skill == PracticeSkill.Blue)
            {
                if (Blue == null) { Cancel(); return; }
                Blue.Launch(origin, direction.X < 0 ? -1 : 1);
                effects.Add(current);
                rechargeLength = RechargeTicks;
                recharge = live ? 0 : rechargeLength;
                ++Shots;
                Stage = CastStage.Controlling;
                deadline = now + BlueControl.MaxMs;
                return;
            }
            if (Skill == PracticeSkill.Void)
            {
                if (!float.IsFinite(domainRadius) || domainRadius <= 0) { Cancel(); return; }
                current.Domain = new DomainField(origin, domainRadius);
                rechargeLength = DomainField.Lifetime;
            }
            else if (Skill == PracticeSkill.Purple)
            {
                current.Purple = new PurpleFlight(origin + direction * PurpleFlight.Muzzle, direction, chargeMs);
                rechargeLength = PurpleFlight.Lifetime;
            }
            else
            {
                current.Flight = new RedFlight(origin, direction, Math.Clamp((float)chargeMs / FullMs, 0f, 1f));
                rechargeLength = RechargeTicks;
                // Sweep the muzzle segment too, including nearby walls.
                if (Flight.Step(contact)) ++Impacts;
            }
            effects.Add(current);
            ++Shots;
            recharge = live ? 0 : rechargeLength;
        }
        Cancel();
    }
}

// Local practice object, no network ID, tile edits, damage or NPC mutations.
// Collision runs in world pixels. Draw calls never advance the flight.
internal sealed class RedFlight
{
    internal const int Speed = 32, Range = 720, HitRadius = 4, BurstTicks = 25;
    private readonly Vector2 origin;
    private int age;
    internal Vector2 Center { get; private set; }
    internal Vector2 Direction { get; }
    internal int Distance { get; private set; }
    internal float Power { get; }
    internal Contact Impact { get; private set; }
    internal float Radius => 56f + 80f * Power;
    internal float Progress => (float)age / BurstTicks;
    internal bool Finished => age >= BurstTicks;

    internal RedFlight(Vector2 start, Vector2 direction, float power)
    {
        Center = origin = start;
        Direction = direction;
        Power = power;
    }

    // Return true only at the first contact, even if the next update still overlaps.
    internal bool Step(Func<Vector2, Contact> contact)
    {
        if (Impact != Contact.None)
        {
            if (!Finished) ++age;
            return false;
        }
        int end = Math.Min(Range, Distance + Speed);
        while (Distance < end)
        {
            Distance = Math.Min(end, Distance + 2);
            Center = origin + Direction * Distance;
            Impact = contact(Center);
            if (Impact == Contact.None && Distance == Range) Impact = Contact.Range;
            if (Impact != Contact.None) return true;
        }
        return false;
    }
}
