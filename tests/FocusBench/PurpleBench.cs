using System;
using Terraria;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

// For purple-test only. Rounds 1 and 5 can use training recordings. Rounds 2–4
// have explicit synthetic charge times. Round 6 switches back to Red.
public sealed partial class TestSession
{
    private bool fusion, held, closing, endCaptured;
    private int maxContacts;
    private float maxDistance;

    private void PurpleCheck()
    {
        var focus = ModContent.GetInstance<FocusSystem>();
        double t = clock.Elapsed.TotalSeconds;
        if (stage == 4 && Main.instance.IsActive && t > .45)
        {
            attempt++;
            if (attempt == 6) focus.TogglePractice(false);
            Log($"Beginning practice {attempt}");
            pending = true;
            stage = 5;
            prior = "";
            ui = world = maxContacts = 0;
            maxDistance = 0;
            flying = endCaptured = false;
            clock.Restart();
        }
        else if (stage == 5)
        {
            string state = focus.PracticeStage + "/" + focus.PracticeHit;
            int tick = focus.PurpleTicks;
            if (state != prior)
            {
                Log($"shot={attempt} state={state} t={t:F3} tick={tick} charge={focus.PurpleCharge} radius={focus.PurpleRadius:F3} energy={focus.PracticeEnergy:F2} world={world} ui={ui} pos={focus.PracticeCenter}");
                prior = state;
            }
            maxContacts = Math.Max(maxContacts, focus.PurpleContacts);
            maxDistance = Math.Max(maxDistance, focus.PurpleDistance);
            if (attempt == 1 && focus.PracticeStage == "Charging")
            {
                if (!fusion && t >= .50) { fusion = true; Capture("fusion"); }
                if (!held && t >= 1.35) { held = true; Capture("hover"); }
            }
            if (attempt == 4 && !sentRepeat && t >= .6)
                pending = sentRepeat = true;
            if (tick >= 10 && !flying)
            {
                // Send the pointer elsewhere once the projectile is in flight.
                flying = true;
                if (attempt == 1) Capture("launch");
                if (attempt == 2) Capture("early");
            }
            if (attempt == 1 && tick >= 30 && !charged) { charged = true; Capture("flight"); }
            if (attempt == 1 && tick >= 58 && !burst) { burst = true; Capture("rift"); }
            if (attempt == 1 && tick >= 76 && !closing) { closing = true; Capture("closing"); }
            if (tick >= 112 && !endCaptured)
            {
                endCaptured = true;
                Log($"edge={attempt} distance={maxDistance:F1} contacts={maxContacts}");
            }
            if (t > 9) throw new TimeoutException("Practice did not return to idle");
            if (t >= .25 && state == "Idle/Idle" && focus.PracticeEnergy == 1f)
            {
                Log($"done={attempt} shots={focus.PracticeShots} impacts={focus.PracticeImpacts} active={focus.Active} life={target.life}/{health} contacts={maxContacts} range={maxDistance:F1}");
                stage = 6;
                world = ui = 0;
                clock.Restart();
            }
        }
        else if (stage == 6 && t >= .5)
        {
            Log($"normal={attempt} world={world} ui={ui}");
            if (attempt < 6)
            {
                stage = 4;
                clock.Restart();
                return;
            }
            focus.TogglePractice(false);
            Log($"Finished practice={focus.PracticeEnabled} active={focus.Active}");
            stage = 10;
            target.active = false;
            WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
        }
    }
}
