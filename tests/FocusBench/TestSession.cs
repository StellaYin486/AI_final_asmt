using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Diagnostics;
using Terraria.UI;
using System.Threading.Tasks;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.IO;
using Terraria.ModLoader;
using Terraria.GameContent.Creative;

using Terraria.GameInput;
using FocusProbe;

namespace FocusBench;
public sealed class FocusBench : Mod { }
public sealed partial class TestSession : ModSystem
{
    private int stage;
    private Task generation;
    private int frames;
    private const string TestName = "FocusLab";
    private static bool IsTest => !Main.dedServ && Environment.GetEnvironmentVariable("FOCUS_QA_ROOT") == Main.SavePath
        && File.Exists(Path.Combine(Main.SavePath, "focus-test.profile"));
    private void Log(string message) => File.AppendAllText(Path.Combine(Main.SavePath, "probe.log"), DateTime.Now.ToString("HH:mm:ss.fff ") + message + "\n");
    public override void Load()
    {
        if (!IsTest) return;
        if(mode is "gesture-range" or "gesture-test")
            challenge=KeybindLoader.RegisterKeybind(Mod,"Duel","K");
        Main.OnPostDraw += Run;
        if (!ManualRange) On_PlayerInput.UpdateInput += FeedKey;
        Log("Loaded isolated QA system.");
    }
    public override void Unload()
    {
        EndCourse();
        EndFilm();
        Main.OnPostDraw -= Run;
        if (!ManualRange) On_PlayerInput.UpdateInput -= FeedKey;
    }

    // Exercise the live keybind handler without sending keystrokes to macOS.
    private bool pending;
    private void FeedKey(On_PlayerInput.orig_UpdateInput orig)
    {
        orig();
        if(stage==9 && ScriptedMatch && !Main.gameMenu)AimMatch();
        if (mode == "gesture-test" && !Main.gameMenu && stage is 4 or 5)
            AimGesture();
        if (mode == "gesture-test" && !Main.gameMenu && stage is 6 or 7 or 8)
        {
            if (stage == 6) AimMelee();
            else FeedMeleeSwitch();
        }
        if (mode == "melee-test" && !Main.gameMenu && stage is 4 or 5)
            AimMelee();
        if (mode == "melee-test" && !Main.gameMenu && stage is >= 6 and <= 8)
            FeedMeleeSwitch();
        if (mode == "ink-test" && !Main.gameMenu && stage is 4 or 5)
            AimInk();
        if (mode == "guard-test" && !Main.gameMenu && stage == 5)
            AimGuard();
        if (mode is "red-test" or "purple-test" && !Main.gameMenu) AimAtTarget();
        if (!pending || Main.gameMenu) return;
        pending = false;
        const string id = "FocusProbe/ToggleFocus";
        var keys = PlayerInput.CurrentProfile.InputModes[InputMode.Keyboard].KeyStatus[id];
        Log("Simulated input via tML. Binding=" + string.Join(",", keys));
        if (!keys.Contains("G")) return;
        var input = PlayerInput.CurrentProfile.InputModes[InputMode.Keyboard];
        input.Processkey(PlayerInput.Triggers.Current, "G", InputMode.Keyboard);
        input.Processkey(PlayerInput.Triggers.JustPressed, "G", InputMode.Keyboard);
        Log("tML routed G=" + PlayerInput.Triggers.JustPressed.KeyStatus[id]);
    }

    private void Run(GameTime time)
    {
        try {
            if (++frames % 300 == 0) Log($"stage={stage} menu={Main.menuMode} ingame={!Main.gameMenu} focus={Main.instance.IsActive}");
            if (stage == 0 && frames > 90 && Main.gameMenu && Main.menuMode == 0) {
                stage = 1;
                Log("Entering test profile.");
                Main.LoadPlayers();
                var file = Main.PlayerList.FirstOrDefault(p => !p.IsCloudSave && p.Name == TestName);
                if (file == null) {
                    var player = new Player {name = TestName, difficulty = 0,
                        savedPerPlayerFieldsThatArentInThePlayerClass = new Player.SavedPlayerDataWithAnnoyingRules()};
                    CreativePowerManager.Instance.ResetDataForNewPlayer(player);
                    Directory.CreateDirectory(Main.PlayerPath);
                    file = new PlayerFileData(Path.Combine(Main.PlayerPath, TestName + ".plr"), false) {
                        Player = player, Name = TestName, Metadata = FileMetadata.FromCurrentSettings(FileType.Player)
                    };
                    file.SetAsActive();
                    Player.SavePlayer(file, true);
                }
                file.SetAsActive();
                Main.LoadWorlds();
                if (!Main.WorldList.Any(w => !w.IsCloudSave && w.Name == TestName)) {
                    Main.maxTilesX = 4200; Main.maxTilesY = 1200;
                    Main.GameMode = 0; Main.worldName = Main.newWorldName = TestName;
                    Main.ActiveWorldFileData = WorldFile.CreateMetadata(TestName, false, 0);
                    Main.ActiveWorldFileData.SetSeed("260514");
                    Main.menuMode = 10;
                    Log("Generating local test world.");
                    generation = WorldGen.CreateNewWorld();
                }
            }
            if (stage == 1 && (generation == null || generation.IsCompleted)) {
                generation?.GetAwaiter().GetResult();
                Main.LoadWorlds();
                var world = Main.WorldList.First(w => !w.IsCloudSave && w.Name == TestName);
                world.SetAsActive();
                Main.menuMode = 10;
                stage = 2;
                Log("Starting local game.");
                WorldGen.playWorld();
            }
            if (stage == 2 && !Main.gameMenu && Main.LocalPlayer.active) {
                stage = 3;
                Log("World active.");
                clock.Restart();
            }
            else if (stage >= 3 && stage < 10 && !Main.gameMenu) {
                FilmAfterDraw();
                Measure();
            }
        }
        catch (Exception ex) { EndFilm(); stage = -1; Log(ex.ToString()); Main.instance.Exit(); }
    }

    private readonly Stopwatch clock = new();
    private int ui, input, world, players, npcs, projectiles, draws;
    private double time0;
    private int samples;
    private double average;
    public override void UpdateUI(GameTime time) => ui++;
    public override void PostUpdateInput(){input++;DuelInput();}
    public override void PreUpdateEntities() => world++;
    public override void PostUpdatePlayers() => players++;
    public override void PostUpdateNPCs() => npcs++;
    public override void PostUpdateProjectiles() => projectiles++;
    private double Luminance()
    {
        var gpu = Main.instance.GraphicsDevice;
        var region = new Rectangle(Main.screenWidth/2 - 128, Main.screenHeight/2 - 80, 256, 160);
        // In the ink drill a live round crosses the right side after G. Compare
        // the left side even on the first frame, away from the muzzle and trail.
        if (mode == "ink-test") region = new Rectangle(Main.screenWidth/2 - 240, Main.screenHeight/2 - 80, 144, 160);
        var pixels = new Color[region.Width * region.Height];
        gpu.GetBackBufferData<Color>(region, pixels, 0, pixels.Length);
        return pixels.Average(c => 0.2126 * c.R + 0.7152 * c.G + 0.0722 * c.B);
    }

    public override void ModifyInterfaceLayers(List<GameInterfaceLayer> layers)
    {
        if(replayStream!=null && FilmFlag && stage is >=4 and <=9)
        {
            // Omit hotbar and idle pointer in the test highlight reel only.
            layers.RemoveAll(x=>x.Name is "Vanilla: Hotbar" or "Vanilla: Resource Bars" or
                "Vanilla: Mouse Text" or "Vanilla: Cursor" or "Vanilla: Interface Logic 4");
            return;
        }
        // Incoming guard volleys intentionally change the sampled scene.
        if (ManualRange || mode is "guard-test" or "melee-test" or "gesture-test" || stage < 4 || stage > 8 || !IsTest) return;
        bool practice = ScriptedRange;
        // Link-test uses the blank frame round. A practice replay only has a
        // short waiting period before a specific, intentionally lit spell.
        if (!practice && mode != "test" && (confirmedAt == 0 || attempt != confirmedAt + 2)) return;
        bool tint = layers.Exists(x => x.Name == "FocusProbe: World tint");
        if (!practice && (stage == 4 || stage == 6 || stage == 8) && draws == 20) {
            layers.Insert(0, new LegacyGameInterfaceLayer("Test: Recovery", () => {
                Log($"stage={stage} tint={tint} brightness={Luminance():F2}"); return true;
            }, InterfaceScaleType.None));
        }
        if (stage != 5 || samples >= 3) return;
        var focus = ModContent.GetInstance<FocusSystem>();
        if (!focus.Active || (practice && focus.PracticeStage != "Ready")) return;
        double due = mode == "ink-test" ? (samples == 0 ? 0 : recognitionAt < 0 ? double.MaxValue : recognitionAt + samples * .5)
            : practice ? .05 + samples * .05 : .4 + samples * .6;
        if (clock.Elapsed.TotalSeconds < due) return;
        string layer = practice ? "Practice" : "Recognition";
        if (!layers.Exists(x => x.Name == "FocusProbe: " + layer)) return;
        // Bracket all FocusProbe layers on the same rendered frame. Measuring
        // the centre excludes the top status label and avoids day/night drift.
        int first = layers.FindIndex(x => x.Name.StartsWith("FocusProbe: "));
        int last = layers.FindLastIndex(x => x.Name.StartsWith("FocusProbe: "));
        layers.Insert(first, new LegacyGameInterfaceLayer("Test: Before", () => {
            average = Luminance(); return true;
        }, InterfaceScaleType.None));
        layers.Insert(last+2, new LegacyGameInterfaceLayer("Test: After", () => {
            double after = Luminance();
            Log($"sample={++samples} before={average:F3} after={after:F3} ratio={after/average:F4} tint={tint} layer={layer} world={world} ui={ui}");
            return true;
        }, InterfaceScaleType.None));
    }

    private void Next(string name)
    {
        if (stage > 3) Log($"{name} seconds={clock.Elapsed.TotalSeconds:F4} draws={draws} input={input} ui={ui} world={world} players={players} npcs={npcs} projectiles={projectiles} dayTicks={Main.time-time0:F0}");
        ui = input = world = players = npcs = projectiles = draws = 0;
        time0 = Main.time;
        stage++;
        clock.Restart();
    }

    private readonly string mode = Environment.GetEnvironmentVariable("FOCUS_TEST_KIND") ?? "test";
    private int attempt;
    private int confirmedAt;
    private bool waiting;
    private bool sentRepeat;
    private string lastState;
    private void LinkCheck()
    {
        var focus = ModContent.GetInstance<FocusSystem>();
        double seconds = clock.Elapsed.TotalSeconds;
        bool live = mode == "live-test";
        if (stage == 3 && Main.instance.IsActive && !waiting)
        {
            waiting = true;
            Log("Window active. Starting warmup.");
            clock.Restart();
            return;
        }
        if (stage == 3 && waiting && seconds >= (live ? 5 : 2) && Main.instance.IsActive)
        {
            Log("Starting " + mode);
            Next("Warmup");
        }
        if (stage == 4 && seconds > 1.2 && Main.instance.IsActive)
        {
            pending = true;
            attempt++;
            stage = 5;
            ui = input = world = players = npcs = projectiles = draws = 0;
            clock.Restart();
            return;
        }
        if (stage == 5)
        {
            if (lastState != focus.LinkState)
            {
                lastState = focus.LinkState;
                Log($"round={attempt} state={lastState} hands={focus.ConfirmedHands}");
            }
            if (confirmedAt > 0 && attempt == confirmedAt + 1 && !sentRepeat && seconds >= 0.6)
            {
                pending = sentRepeat = true;
            }
            if (seconds > .10 && !focus.Active)
            {
                if (confirmedAt == 0 && focus.ConfirmedHands > 0) confirmedAt = attempt;
                Log($"result={attempt} elapsedMs={(int)clock.Elapsed.TotalMilliseconds} hands={focus.ConfirmedHands} world={world} ui={ui}");
                stage = 6;
                ui = world = draws = 0;
                clock.Restart();
            }
        }
        else if (stage == 6 && !Main.instance.IsActive)
        {
            ui = world = draws = 0;
            clock.Restart();
        }
        else if (stage == 6 && seconds >= .65)
        {
            Log($"restored={attempt} world={world} ui={ui} hands={focus.ConfirmedHands}");
            if (confirmedAt > 0 ? attempt >= confirmedAt + 3 : attempt >= (live ? 3 : 1))
            {
                Log($"Link end hands={focus.ConfirmedHands} active={focus.Active}");
                stage = 10;
                WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
            }
            else
            {
                stage = 4;
                clock.Restart();
            }
        }
    }

    private void Measure()
    {
        draws++;
        if (mode is "gesture-range" or "gesture-test") { GestureCheck(); return; }
        if (mode is "melee-test" or "melee-range") { MeleeCheck(); return; }
        if (mode is "guard-test" or "guard-range") { GuardCheck(); return; }
        if (mode is "ink-test" or "ink-range") { InkCheck(); return; }
        if (mode == "purple-test" && stage > 3) { PurpleCheck(); return; }
        if (mode == "blue-test" && stage > 3) { BlueCheck(); return; }
        if (mode == "void-test" && stage > 3) { VoidCheck(); return; }
        if (ScriptedRange) { RedCheck(); return; }
        if (mode == "link-test" || mode == "live-test") { LinkCheck(); return; }
        var focus = ModContent.GetInstance<FocusSystem>();
        double sec = clock.Elapsed.TotalSeconds;
        if (stage == 3 && sec >= 2 && Main.instance.IsActive) Next("Warmup");
        else if (stage == 4 && sec >= 2) { Next("Normal"); pending = true; }
        else if (stage == 5 && sec > 0.15 && !focus.Active) Next("Focus");
        else if (stage == 6 && sec >= 2) { Next("Restored"); pending = true; }
        else if (stage == 7 && !sentRepeat && sec >= 1) pending = sentRepeat = true;
        else if (stage == 7 && sec > .15 && !focus.Active) Next("Repeated");
        else if (stage == 8 && sec >= 1) {
            Next("AfterRepeat");
            stage = 10;
            Log($"End, samples={samples}, active={focus.Active}, saving QA world and exiting.");
            WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
        }
    }
}
