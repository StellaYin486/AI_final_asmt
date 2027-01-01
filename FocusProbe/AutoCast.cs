using System;
using System.IO;
using Microsoft.Xna.Framework;
using Terraria;

namespace FocusProbe;

public sealed partial class FocusSystem
{
    // Only a launcher with a fresh loopback capability AND a disposable
    // profile can opt in. Normal worlds and the guided course remain unchanged.
    private string autoKey;
    private long retryWatchAt;
    private bool watchConnected, waitReady, disconnected;
    public bool AutoCasting => autoKey != null && LivePracticeEnabled && lane != null;
    public bool AutoPaused { get; private set; }
    public bool AutoWatching => AutoCasting && watchConnected && !waitReady;
    private bool UIBlocksWatch => AutoCasting && (Main.playerInventory || Main.gamePaused ||
        Main.LocalPlayer.talkNPC >= 0 || Main.LocalPlayer.chest != -1 || Main.LocalPlayer.sign != -1);

    private void ConfigureWatch()
    {
        string keyValue = Environment.GetEnvironmentVariable("FOCUS_AUTO_KEY");
        if (keyValue == null || keyValue.Length != 32 ||
            !Array.TrueForAll(keyValue.ToCharArray(), c => c is >= 'a' and <= 'f' or >= '0' and <= '9') ||
            Environment.GetEnvironmentVariable("FOCUS_TEST_KIND") is not ("gesture-range" or "gesture-test") ||
            Environment.GetEnvironmentVariable("FOCUS_QA_ROOT") != Main.SavePath ||
            !File.Exists(Path.Combine(Main.SavePath, "focus-test.profile"))) return;
        autoKey = keyValue;
    }

    private void EndWatch()
    {
        if (!watchConnected) return;
        replay.Cancel();
        watchConnected = waitReady = false;
    }

    private void WatchDisconnected(long now)
    {
        EndWatch();
        if (!disconnected)
            Main.NewText("手势连接已断开，键鼠操作仍可用。", Color.LightSteelBlue);
        disconnected = true;
        retryWatchAt = now + 2500;
    }

    private bool PollWatch(long now)
    {
        // A held key never toggles repeatedly. Cancelling comes before reading
        // queued packets, even if a CAST is already in this frame's inbox.
        if (key.JustPressed)
        {
            AutoPaused = !AutoPaused;
            retryWatchAt = 0;
            CancelPractice();
            Main.NewText(AutoPaused ? "手势识别已暂停" : "自动结印已恢复", Color.LightSteelBlue);
            return false;
        }
        if (AutoPaused) return false;
        if (trial.Busy) return true;
        if (!trial.CanStartLive || melee?.CutAge >= 0)
        {
            EndWatch();
            return false;
        }
        if (!watchConnected)
        {
            if (now < retryWatchAt) return false;
            replay.Watch(autoKey);
            watchConnected = waitReady = true;
        }
        while (replay.TryTake(out var message, out long arrival))
        {
            if (waitReady && message.Kind == "READY")
            {
                waitReady = disconnected = false;
                continue;
            }
            if (waitReady || message.Kind == "ERROR")
            {
                WatchDisconnected(now);
                return false;
            }
            // A session may remain idle indefinitely. A delivered lock may
            // not hang around in the input queue while the game is stalled.
            long received = Math.Max(now, Now);
            if (!trial.LockFromWatch(message, arrival, received))
            {
                EndWatch();
                return false;
            }
            // Transfer the live socket to the usual charge/release/Blue code.
            watchConnected = false;
            ink?.Interrupt();
            melee?.Interrupt();
            BluePulses = 0;
            PracticeAim = SampleAim();
            audio?.Lock(trial.Skill);
            return true;
        }
        return false;
    }
}
