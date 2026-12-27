using Terraria;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

public sealed partial class TestSession
{
    private string previousAction;
    private int previousCueDraws;
    private bool previousAttackDown;

    // Record phase transitions only inside the disposable drill. No raw
    // mouse coordinates, system input, screenshots or camera data.
    private void TrackManualMelee()
    {
        var f = ModContent.GetInstance<FocusSystem>();
        if (Main.gameMenu || !f.MeleeEnabled) return;
        string phase = f.MeleeMode ? f.MeleeStage : "Ranged";
        bool attacking = phase == "Basic" || phase == "Recovery" || phase == "Window";
        bool down = attacking && f.MeleeInputDown;
        string action = $"{phase} step={f.MeleeStep} result={f.MeleeFeedback}";
        if (previousAction == action && previousAttackDown == down) return;
        int draws = f.MeleeCueDraws;
        Log($"practice tick={world} {action} age={f.MeleeFrame} held={down} cues={f.MeleeWindows} cueDraws={draws - previousCueDraws} flashes={f.MeleeFlashes} ui={Main.LocalPlayer.mouseInterface} inventory={Main.playerInventory} focus={Main.instance.IsActive}");
        previousAction = action;
        previousAttackDown = down;
        previousCueDraws = draws;
    }
}
