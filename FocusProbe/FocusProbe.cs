using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using Terraria.GameInput;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.GameContent;
using Terraria.ID;
using Terraria.Localization;
using Terraria.ModLoader;
using Terraria.UI;

namespace FocusProbe;

public sealed class FocusProbe : Mod { }

public sealed partial class FocusSystem : ModSystem
{
    internal const double Duration = 4.0;
    private readonly Stopwatch timer = new();
    private ModKeybind key;
    private ModKeybind changeAttack;
    private readonly FocusBridge bridge = new();
    public string LinkState { get; private set; } = "Idle";
    public int ConfirmedHands { get; private set; }
    private bool checkedDefault;
    public bool Active => PracticeEnabled ? trial.Focusing && !trial.Expired(Now)
        : timer.IsRunning && timer.Elapsed.TotalSeconds < Duration;
    private static bool InWorld => !Main.dedServ && Main.netMode == NetmodeID.SinglePlayer
        && !Main.gameMenu && Main.LocalPlayer.active && !Main.LocalPlayer.dead;

    public override void Load()
    {
        if (Main.dedServ) return;
        ConfigureWatch();
        key = KeybindLoader.RegisterKeybind(Mod, "ToggleFocus", "G");
        changeAttack = KeybindLoader.RegisterKeybind(Mod, "ChangeAttack", "V");
        On_NPC.UpdateNPC += UpdateTarget;
        On_Projectile.Update += UpdateArrow;
        Main.instance.Deactivated+=LoseFocus;
        Main.OnPostDraw+=WhileInactive;
    }

    public override void Unload()
    {
        if (!Main.dedServ)
        {
            On_NPC.UpdateNPC -= UpdateTarget;
            On_Projectile.Update -= UpdateArrow;
            Main.instance.Deactivated-=LoseFocus;
            Main.OnPostDraw-=WhileInactive;
        }
        EndPractice();
        replay.Dispose();
        SorcererLayer.Release();
        ForceVfx.Unload();
        PurpleVisuals.Unload();
        BlueVisuals.Unload();
        InkVisuals.Unload();
        MeleeVisuals.Unload();
        GuardVisuals.Unload();
        DomainVisuals.Unload();
        ResetFocus();
        bridge.Dispose();
        key = null;
        changeAttack = null;
    }

    // macOS suspends the world's update loop on focus loss, including
    // PostUpdateInput. Revoke the socket before a queued CAST can be read.
    private void LoseFocus(object sender,EventArgs _)
    {
        if (stateHidden) return;
        stateHidden=true;
        if (PracticeEnabled)
        {
            CancelPractice();
            ink?.Interrupt();
            melee?.Interrupt();
            previousBlue=false;
            audio?.Silence();
        }
        ResetFocus();
    }
    private bool stateHidden;
    private void WhileInactive(GameTime time)
    {
        if(!Main.instance.IsActive) LoseFocus(this,EventArgs.Empty);
        else stateHidden=false;
    }

    public override void OnWorldUnload()
    {
        EndPractice();
        ResetFocus();
    }

    private void ResetFocus()
    {
        if (timer.IsRunning) bridge.Cancel();
        timer.Reset();
        LinkState = "Idle";
    }

    private void StartRecognition()
    {
        if (!InWorld || Active) return;
        timer.Restart();
        LinkState = "Connecting";
        bridge.Begin();
    }

    public override void PostUpdateInput()
    {
        if (Main.dedServ) return;
        if (Main.instance.IsActive) stateHidden=false;
        if (Blocked || UIBlocksWatch)
        {
            ink?.Interrupt();
            melee?.Interrupt();
            if (PracticeEnabled) CancelPractice();
            ResetFocus();
            return;
        }
        // Existing Custom profiles can leave a newly registered action unbound.
        // Apply the free default once, after tML has finished loading the profile.
        if (!checkedDefault)
        {
            checkedDefault = true;
            var assigned = key.GetAssignedKeys();
            var actions = PlayerInput.CurrentProfile.InputModes[InputMode.Keyboard].KeyStatus;
            if (assigned.Count == 0 && !actions.Values.Any(keys => keys.Contains("G")))
                assigned.Add("G");
            var toggle = changeAttack.GetAssignedKeys();
            if (toggle.Count == 0 && !actions.Values.Any(keys => keys.Contains("V")))
                toggle.Add("V");
        }
        if (PracticeEnabled)
        {
            if (melee != null && changeAttack.JustPressed && !trial.Busy &&
                !key.JustPressed && !Main.playerInventory && !Main.LocalPlayer.mouseInterface)
            {
                melee.SwitchMode();
                ink.Interrupt();
            }
            PracticeInput();
            return;
        }
        if (!Active) ResetFocus();
        if (key.JustPressed && !Active)
        {
            StartRecognition();
            return;
        }
        // Repeated presses never replace the connection, reset its clock,
        // or prevent a hand result arriving on this update from being read.
        while (Active && bridge.TryTake(out var status))
        {
            switch (status)
            {
                case "READY": LinkState = "Ready"; break;
                case "HAND" when LinkState == "Ready" && Active:
                    ConfirmedHands++;
                    ResetFocus();
                    Main.NewText(Language.GetTextValue("Mods.FocusProbe.HandSeen"), 122, 237, 204);
                    return;
                case "OFFLINE":
                case "ERROR":
                    if (LinkState != "Ready" && status == "OFFLINE")
                    {
                        // Leave the connection status visible until the request expires.
                        LinkState = "Offline";
                        break;
                    }
                    ResetFocus();
                    Main.NewText(Language.GetTextValue("Mods.FocusProbe.Disconnected"), 255, 196, 122);
                    return;
            }
        }
    }

    public override void ModifyInterfaceLayers(List<GameInterfaceLayer> layers)
    {
        if (PracticeEnabled && InWorld)
        {
            // The temporary duel profile starts with ten empty item slots.
            // Only replace those empty slots, never an inventory the player uses.
            if(DuelActive && !Main.playerInventory && !Main.mapFullscreen && !Main.ingameOptionsWindow)
            {
                bool empty=true;
                for(int i=0;i<10;i++)
                    if(!Main.LocalPlayer.inventory[i].IsAir){empty=false;break;}
                if(empty)layers.RemoveAll(x=>x.Name=="Vanilla: Hotbar");
                layers.RemoveAll(x=>x.Name=="Vanilla: Resource Bars");
            }
            AddPracticeLayers(layers);
            return;
        }
        if (!Active || !InWorld) return;
        layers.Insert(0, new LegacyGameInterfaceLayer("FocusProbe: Recognition", DrawFocus, InterfaceScaleType.None));
    }

    private bool DrawFocus()
    {
        var pixel = TextureAssets.MagicPixel.Value;
        var batch = Main.spriteBatch;
        int w = Main.screenWidth;
        int width = Math.Min(200, w / 4);
        int left = (w - width) / 2;
        float remaining = (float)Math.Clamp(1 - timer.Elapsed.TotalSeconds / Duration, 0, 1);
        batch.Draw(pixel, new Rectangle(left - 2, 28, width + 4, 7), new Color(13, 21, 29));
        batch.Draw(pixel, new Rectangle(left, 30, (int)(width * remaining), 3), new Color(120, 232, 213));
        string label = Language.GetTextValue("Mods.FocusProbe." + LinkState);
        Utils.DrawBorderString(batch, label, new Vector2(w * 0.5f, 42f),
            LinkState == "Offline" ? new Color(255, 205, 140) : Color.White, 0.85f, 0.5f);
        return true;
    }
}
