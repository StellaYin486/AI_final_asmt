using System;
using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.GameContent;
using Terraria.ID;
using Terraria.Localization;
using Terraria.ModLoader;
using Terraria.UI;
using Vec = System.Numerics.Vector2;

namespace FocusProbe;

public sealed class PracticePose : ModPlayer
{
    public override void PostUpdate()
    {
        if (Main.dedServ || Player.whoAmI != Main.myPlayer || Player.itemAnimation > 0
            || Player.mount.Active || Player.dead) return;
        var focus = ModContent.GetInstance<FocusSystem>();
        if (focus.PoseMelee(Player)) return;
        if (focus.ChargingPractice || focus.InkPosing)
        {
            var aim = focus.InkPosing ? focus.InkAim : focus.PracticeAim;
            // Keep the body's facing after release, including on a leftward
            // cast made with the cursor while standing completely still.
            if (focus.BattleActive && focus.ChargingPractice && focus.LiveSkill is "red" or "purple" && MathF.Abs(aim.X)>.03f)
                Player.ChangeDir(aim.X<0?-1:1);
            float angle = MathF.Atan2(aim.Y * Player.gravDir, aim.X) - MathHelper.PiOver2;
            Player.SetCompositeArmFront(true, Player.CompositeArmStretchAmount.Full, angle);
        }
    }
}

// Local opt-in. The original G / FOCUS/1 behavior is the default in every world.
public sealed class RedTestCommand : ModCommand
{
    public override CommandType Type => CommandType.Chat;
    public override string Command => "redtest";
    public override string Usage => "/redtest";
    public override string Description => Language.GetTextValue("Mods.FocusProbe.PracticeCommand");
    public override void Action(CommandCaller caller, string input, string[] args)
    {
        if (Main.netMode != NetmodeID.SinglePlayer || Main.gameMenu) return;
        ModContent.GetInstance<FocusSystem>().TogglePractice();
    }
}

public sealed class PurpleTestCommand : ModCommand
{
    public override CommandType Type => CommandType.Chat;
    public override string Command => "purpletest";
    public override string Usage => "/purpletest";
    public override string Description => Language.GetTextValue("Mods.FocusProbe.PurpleCommand");
    public override void Action(CommandCaller caller, string input, string[] args)
    {
        if (Main.netMode == NetmodeID.SinglePlayer && !Main.gameMenu)
            ModContent.GetInstance<FocusSystem>().TogglePractice(true);
    }
}

public sealed class LiveTestCommand : ModCommand
{
    public override CommandType Type => CommandType.Chat;
    public override string Command => "livetest";
    public override string Usage => "/livetest";
    public override string Description => Language.GetTextValue("Mods.FocusProbe.LiveCommand");
    public override void Action(CommandCaller caller, string input, string[] args)
    {
        if (Main.netMode != NetmodeID.SinglePlayer || Main.gameMenu) return;
        var focus = ModContent.GetInstance<FocusSystem>();
        focus.ToggleLivePractice();
        Main.NewText(Language.GetTextValue("Mods.FocusProbe." +
            (focus.LivePracticeEnabled ? "LiveOn" : "LiveOff")));
    }
}

public sealed partial class FocusSystem
{
    private static readonly Color RedText = new(255, 152, 147);
    private static readonly Color PurpleText = new(222, 193, 255);
    private PracticeSkill practiceSkill;
    private PracticeSkill? SelectedSkill => LivePracticeEnabled ? trial.CurrentSkill : practiceSkill;
    private bool purpleRange => SelectedSkill == PracticeSkill.Purple;
    private bool blueRange => SelectedSkill == PracticeSkill.Blue;
    private bool voidRange => SelectedSkill == PracticeSkill.Void;
    private Color Accent => voidRange ? new Color(203, 232, 255) :
        blueRange ? new Color(119, 226, 255) : purpleRange ? PurpleText : RedText;
    private string RangeLabel(string suffix) => Label((voidRange ? "Void" :
        blueRange ? "Blue" : purpleRange ? "Purple" : "Practice") + suffix);
    private readonly PracticeBridge replay = new();
    private readonly PracticeTrial trial = new();
    private long Now => PracticeBridge.Now;
    private static string Label(string key) => Language.GetTextValue("Mods.FocusProbe." + key);
    private static bool Blocked => !InWorld || !Main.instance.IsActive || Main.ingameOptionsWindow
        || Main.drawingPlayerChat || Main.editChest || Main.editSign || Main.mapFullscreen
        || (Main.playerInventory && Main.autoPause);
    private static Vector2 Origin => Main.LocalPlayer.MountedCenter - new Vector2(0, 4 * Main.LocalPlayer.gravDir);
    private Vector2 Aim => (Main.MouseWorld - cameraDrift - Origin).SafeNormalize(new Vector2(Main.LocalPlayer.direction, 0));

    public bool PracticeEnabled { get; private set; }
    public bool LivePracticeEnabled { get; private set; }
    public bool LiveReady => LivePracticeEnabled && trial.CanStartLive && !Blocked;
    public string LiveSkill => LivePracticeEnabled ? trial.CurrentSkill switch
    {
        PracticeSkill.Red => "red",
        PracticeSkill.Purple => "purple",
        PracticeSkill.Blue => "blue",
        PracticeSkill.Void => "void",
        _ => ""
    } : "";
    internal bool ChargingPractice => PracticeEnabled && trial.Stage == CastStage.Charging;
    public string PracticeStage => trial.Stage.ToString();
    public int PracticeShots => trial.Shots;
    public int PracticeImpacts => trial.Impacts;
    public float PracticeEnergy => trial.Energy;
    public Vector2 PracticeAim { get; private set; } = Vector2.UnitX;
    public int PurpleTicks => trial.Purple?.Ticks ?? -1;
    public int PurpleCharge => trial.Purple?.ChargeMs ?? -1;
    public int PurpleContacts => trial.Purple?.Contacts ?? 0;
    public float PurpleRadius => trial.Purple?.Radius ?? 0f;
    public float PurpleDistance => trial.Purple?.Distance ?? 0f;
    public string PracticeHit => trial.Purple is PurpleFlight p
        ? p.Ticks < PurpleFlight.FlightTicks ? "Flying" : "Closing"
        : trial.Flight?.Impact.ToString() ?? "Idle";
    private static Vector2 Xna(Vec v) => new(v.X, v.Y);
    public Vector2 PracticeCenter => Xna(trial.Domain?.Center ?? trial.Blue?.Center ?? trial.Purple?.Center ?? trial.Flight?.Center ?? default);

    public void TogglePractice(bool purple = false) => SetRange(purple ? PracticeSkill.Purple : PracticeSkill.Red);
    public void ToggleBluePractice() => SetRange(PracticeSkill.Blue);

    // The isolated training world supplies its own targets. In ordinary
    // single-player worlds /livetest only enables gesture practice.
    public void StartLivePractice(NPC[] targets)
    {
        if (!InWorld || PracticeEnabled) return;
        if (targets==null || targets.Length!=3) return;
        foreach(var n in targets) if (!MeleeRange.Valid(n))return;
        StartBattle(targets);
    }

    public void ToggleLivePractice()
    {
        if (LivePracticeEnabled) { EndPractice(); return; }
        if (!InWorld) return;
        ResetFocus();
        if (PracticeEnabled) EndPractice();
        PracticeEnabled = LivePracticeEnabled = true;
    }

    private void SetRange(PracticeSkill choice)
    {
        if (!InWorld) return;
        ResetFocus();
        bool turnOff = PracticeEnabled && !LivePracticeEnabled && practiceSkill == choice;
        if (PracticeEnabled) EndPractice();
        practiceSkill = choice;
        PracticeEnabled = !turnOff;
        Main.NewText(RangeLabel(turnOff ? "Off" : "On"), Accent);
    }

    private void CancelPractice()
    {
        EndWatch();
        if (trial.Busy) replay.Cancel();
        audio?.CancelLock();
        trial.Cancel();
    }

    private void EndPractice()
    {
        guard?.Clear();
        guard = null;
        melee?.Interrupt();
        melee = null;
        ink = null;
        CancelPractice();
        if (InWorld)
            foreach (var effect in trial.Effects)
                if (effect.Domain?.Freezing == true) ClearArrows(effect.Domain);
        EndBattle();
        fragments.Clear();
        trial.Clear();
        PracticeEnabled = LivePracticeEnabled = false;
    }

    private Vector2 SampleAim()
    {
        // Returning to basic attacks during the field must restore the mouse.
        if ((LivePracticeEnabled || guard != null) && !trial.Busy) return Aim;
        if (voidRange) return new Vector2(Main.LocalPlayer.direction * .68f, -.73f);
        return blueRange ? new Vector2(Main.LocalPlayer.direction, 0) : Aim;
    }

    private bool StaleInput(long now)
    {
        if (!trial.Expired(now)) return false;
        if (trial.Stage != CastStage.Controlling || trial.Blue == null ||
            !replay.ResumeBlue(trial.Blue, now)) return true;
        return trial.Expired(now);
    }

    private void PracticeInput()
    {
        if (Blocked) { CancelPractice(); return; }
        long now = Now;
        // Keep drawing, arm pose and commit on the same input sample, even
        // when tML temporarily switches the mouse into UI coordinates.
        PracticeAim = SampleAim();
        if (AutoCasting)
        {
            if (!PollWatch(now)) return;
            now = Now;
        }
        // Preserve the original G contract for other worlds and guided runs.
        else if (key.JustPressed && (LivePracticeEnabled ? trial.BeginLive(now) : trial.Begin(now, practiceSkill)))
        {
            ink?.Interrupt();
            melee?.Interrupt();
            BluePulses = 0;
            if (!LivePracticeEnabled) fragments.Clear();
            replay.Begin();
            return;
        }
        if (StaleInput(now)) { CancelPractice(); return; }
        while (trial.Listens && replay.TryTake(out var message, out long arrival))
        {
            if (AutoCasting && message.Kind == "CAST" && now-arrival > 180)
            {
                CancelPractice();
                return;
            }
            // This drill simulates waiting only. No replay can fire a spell.
            if (!LivePracticeEnabled && ink != null && guard == null && message.Kind is "LOCK" or "CAST")
            {
                CancelPractice();
                return;
            }
            var aim = PracticeAim;
            trial.Accept(message, now, new Vec(aim.X, aim.Y));
            // LOCK and CAST may arrive in the same input frame. Select the
            // gesture's aiming convention before accepting the next event.
            if (LivePracticeEnabled && message.Kind == "LOCK" && trial.Stage == CastStage.Charging)
            {
                PracticeAim = SampleAim();
                audio?.Lock(trial.Skill);
            }
            if (trial.Stage==CastStage.Idle) audio?.CancelLock();
            if (!trial.Listens)
            {
                replay.Cancel();
                if (message.Kind == "ERROR")
                    Main.NewText(LivePracticeEnabled ? Label("LiveError") : RangeLabel("Error"), Accent);
                break;
            }
        }
    }

    public override void PreUpdateEntities()
    {
        if (!PracticeEnabled) return;
        if (!InWorld) { EndPractice(); return; }
        long now = Now;
        if (Blocked || UIBlocksWatch || StaleInput(now)) CancelPractice();
        var pos = voidRange ? Main.LocalPlayer.Bottom : Origin;
        float radius = voidRange ? (new Vector2(Main.screenWidth, Main.screenHeight) /
            Main.GameViewMatrix.Zoom).Length() * .55f : 0f;
        int before=trial.Shots;
        trial.WorldStep(now, !Blocked && !UIBlocksWatch, new Vec(pos.X, pos.Y), Touching, radius);
        BattleTick(before);
        melee?.Update(PracticeAim, Blocked || trial.Busy);
        ink?.Update(Origin, PracticeAim, Blocked || trial.Busy || MeleeMode);
        fragments.RemoveAll(piece => piece.Field.Finished);
        for (int i = 0; i < trial.Effects.Count; i++)
        {
            var effect = trial.Effects[i];
            if (effect.Domain?.Ticks == DomainField.FreezeTicks) ClearArrows(effect.Domain);
            if (!BattleActive && effect.Purple != null) CheckPurpleTargets(effect.Purple);
        }
        if (trial.Blue?.Active == true && !WorldGen.InWorld((int)PracticeCenter.X / 16, (int)PracticeCenter.Y / 16, 10))
            CancelPractice();
    }

    private static void CheckPurpleTargets(PurpleFlight purple)
    {
        foreach (var npc in Main.ActiveNPCs)
        {
            if (npc.type != NPCID.TargetDummy && !npc.CanBeChasedBy()) continue;
            purple.TryContact(npc.whoAmI, new Vec(npc.Center.X, npc.Center.Y),
                new Vec(npc.width * .5f, npc.height * .5f));
        }
    }

    private Contact Touching(Vec center)
    {
        const int r = RedFlight.HitRadius;
        var box = new Rectangle((int)center.X - r, (int)center.Y - r, r * 2, r * 2);
        if (box.Left < 16 || box.Top < 16 || box.Right >= (Main.maxTilesX - 1) * 16
            || box.Bottom >= (Main.maxTilesY - 1) * 16
            || Collision.SolidCollision(new Vector2(box.X, box.Y), box.Width, box.Height))
            return Contact.Wall;
        foreach (var npc in Main.ActiveNPCs)
            if (box.Intersects(npc.Hitbox) && (BattleActive ? CanHurt(npc) : (npc.type == NPCID.TargetDummy || npc.CanBeChasedBy())))
                return Contact.Enemy;
        return Contact.None;
    }

    private void AddPracticeLayers(List<GameInterfaceLayer> layers)
    {
        // The 26-frame insert covers the world and its health bars. Draw
        // it over the HUD without altering the player's UI settings.
        if (melee != null && melee.CutAge >= 0)
        {
            layers.Add(new LegacyGameInterfaceLayer("FocusProbe: Finisher", melee.DrawFinisher, InterfaceScaleType.None));
            return;
        }
        int at = 0;
        if (ink != null || trial.Stage == CastStage.Charging || trial.Effects.Count > 0)
            layers.Insert(at++, new LegacyGameInterfaceLayer("FocusProbe: Spell", DrawPracticeScene, InterfaceScaleType.Game));
        if ((melee == null && !LivePracticeEnabled) || MeleeHintsEnabled)
            layers.Insert(at, new LegacyGameInterfaceLayer("FocusProbe: Practice", DrawPracticeMeter, InterfaceScaleType.None));
    }

    private bool DrawPracticeScene()
    {
        // A second field extends coverage without stacking full-screen flashes.
        if (trial.LatestDomain is DomainField field) DrawDomain(field);
        ink?.Draw();
        melee?.Draw();
        if (trial.Stage == CastStage.Charging && Active && (!BattleActive || voidRange))
        {
            long now = Now;
            Vector2 anchor=BattleActive?CastAnchor():Origin+PracticeAim*
                (voidRange ? 21f : blueRange ? 20f : purpleRange ? PurpleFlight.Muzzle : 23f);
            if (voidRange)
                DomainVisuals.Charge(anchor - Main.screenPosition,
                    Main.LocalPlayer.Bottom - Main.screenPosition, trial.Seconds(now));
            else if (blueRange)
                BlueVisuals.Charge(anchor - Main.screenPosition, trial.Seconds(now));
            else if (purpleRange)
                PurpleVisuals.Charge(anchor - Main.screenPosition,
                    PracticeAim, trial.Seconds(now), trial.Glow(now));
            else
                RedVisuals.Charge(anchor - Main.screenPosition, trial.Seconds(now), trial.Glow(now));
        }
        for (int i = 0; i < trial.Effects.Count; i++)
            DrawEffect(trial.Effects[i]);
        if (BattleActive) DrawBattleFront();
        guard?.Draw();
        return true;
    }

    private void DrawEffect(PracticeEffect effect)
    {
        if (effect.Blue?.Launched == true) DrawBlue(effect.Blue);
        if (effect.Purple is PurpleFlight p)
            PurpleVisuals.Flight(Xna(p.Start) - Main.screenPosition, Xna(p.Direction), p.Age, p.Radius, p.Full);
        if (effect.Flight is RedFlight f)
        {
            Vector2 center = Xna(f.Center) - Main.screenPosition;
            if (f.Impact == Contact.None)
                RedVisuals.Shot(center, new Vector2(f.Direction.X, f.Direction.Y), f.Distance, f.Power);
            else
                RedVisuals.Burst(center, f.Radius, f.Progress, f.Power);
        }
    }

    private bool DrawPracticeMeter()
    {
        if (Main.mapFullscreen || Main.ingameOptionsWindow) return true;
        long now = Now;
        bool charging = trial.Stage == CastStage.Charging;
        float fraction = trial.Blue?.Active == true ? Math.Abs(PracticeAxis)
            : charging && !blueRange ? trial.Glow(now) : Active ? trial.Remaining(now) : trial.Energy;
        string text = trial.Stage switch
        {
            CastStage.Connecting => Label("Connecting"),
            CastStage.Ready when LivePracticeEnabled => Label("LiveWaiting"),
            CastStage.Ready when ink != null && guard == null => Label("InkWait"),
            CastStage.Ready => RangeLabel("Waiting"),
            CastStage.Charging when blueRange => Label("BlueCharge"),
            CastStage.Controlling when !trial.Blue.Tracked(now) => Label("BlueLost"),
            CastStage.Controlling when fraction < .001f => Label("BlueStill"),
            CastStage.Controlling => Label(PracticeAxis < 0 ? "BlueLeft" : "BlueRight") + $"  {Math.Round(fraction * 100)}%",
            CastStage.Charging when purpleRange && fraction >= 1f => Label("PurpleHover"),
            CastStage.Charging => RangeLabel("Charge") + $"  {(int)(fraction * 100)}%",
            CastStage.Pending => RangeLabel("Fire"),
            _ when LivePracticeEnabled => Label(trial.CanStartLive ? "LiveReady" : "LiveEffect"),
            _ when ink != null && guard == null => Label("InkReady"),
            _ when trial.Domain is DomainField d => Label(d.Freezing ? "VoidOpen" : "VoidClosing"),
            _ when guard != null => Label("GuardReady"),
            _ when trial.Purple is PurpleFlight p => p.Full ? Label("PurpleFull")
                : Label("PurpleEarly") + $"  {(int)(p.Ratio * 100)}%",
            _ => RangeLabel(trial.CanStart ? "Ready" : "Refill")
        };
        if (ink != null)
        {
            if (melee != null && !trial.Busy)
            {
                melee.DrawHint(changeAttack);
                return true;
            }
            if (guard != null) { guard.DrawHint(text); return true; }
            Utils.DrawBorderString(Main.spriteBatch, text, new Vector2(Main.screenWidth * .5f, 76f),
                Active ? new Color(165, 239, 255) : Color.White, .84f, .5f);
            return true;
        }
        int width = Math.Min(184, Main.screenWidth / 5);
        int x = (Main.screenWidth - width) / 2;
        var batch = Main.spriteBatch;
        var pixel = TextureAssets.MagicPixel.Value;
        batch.Draw(pixel, new Rectangle(x - 2, 27, width + 4, 8), new Color(23, 9, 15) * .9f);
        batch.Draw(pixel, new Rectangle(x, 29, (int)(fraction * width), 4),
            voidRange ? new Color(121, 140, 251) : blueRange ? new Color(12, 145, 255) :
                purpleRange ? new Color(141, 62, 244) : new Color(247, 42, 65));
        batch.Draw(pixel, new Rectangle(x, 29, (int)(fraction * width), 1), Accent);
        Utils.DrawBorderString(batch, text, new Vector2(Main.screenWidth * .5f, 40f),
            charging ? Accent : Color.White, .84f, .5f);
        return true;
    }
}
