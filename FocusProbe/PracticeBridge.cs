using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace FocusProbe;

internal enum PracticeSkill { Red, Purple, Blue, Void }

internal readonly record struct CastEvent(string Kind, int TimeMs = 0, int ChargeMs = 0,
                                          PracticeSkill Skill = PracticeSkill.Red,
                                          int Axis = 0, bool Tracked = false);

// Only the input thread consumes these events. Swapping the session also swaps
// its inbox, so even an already queued CAST cannot leak into a later request.
internal sealed class PracticeBridge : IDisposable
{
    private const int ControlMs = 12000;
    private static readonly Stopwatch Clock = Stopwatch.StartNew();
    internal static long Now => Clock.ElapsedMilliseconds;
    private readonly object gate = new();
    private readonly int port;
    private Session current;
    private bool disposed;

    internal PracticeBridge(int port = 47654)
    {
        if (port is < 1 or > 65535) throw new ArgumentOutOfRangeException(nameof(port));
        this.port = port;
    }

    internal void Begin() => SwitchSession(true, false);

    internal void Watch(string key)
    {
        if (key == null || key.Length != 32 || !Array.TrueForAll(key.ToCharArray(),
             c => c is >= 'a' and <= 'f' or >= '0' and <= '9'))
            throw new ArgumentException("Invalid auto session key.");
        SwitchSession(true, false, key);
    }
    internal void Cancel() => SwitchSession(false, false);
    public void Dispose() => SwitchSession(false, true);

    private void SwitchSession(bool begin, bool dispose, string key = null)
    {
        Session previous;
        lock (gate)
        {
            if (disposed) return;
            disposed = dispose;
            previous = current;
            current = begin ? new Session(port, key) : null;
        }
        if (previous != null) _ = previous.StopAsync();
    }

    internal bool TryTake(out CastEvent value) => TryTake(out value, out _);

    internal bool TryTake(out CastEvent value, out long arrival)
    {
        lock (gate)
        {
            value = default;
            arrival = 0;
            return current != null && current.TryTake(out value, out arrival);
        }
    }

    internal bool ResumeBlue(BlueControl ball, long now)
    {
        lock (gate)
            return current != null && current.ResumeBlue(ball, now);
    }

    private sealed class Session
    {
        private readonly Queue<(CastEvent Event, long Received)> inbox = new();
        private CastEvent? latestAxis;
        private long firstAt, receivedAt;
        private int firstSource;
        // Two independent 4 s phases plus a small allowance for local I/O.
        private readonly CancellationTokenSource deadline = new(8500);
        private readonly Task worker;

        internal Session(int port, string key) => worker = Task.Run(() => RunAsync(port, key));

        // Preserve the ordered handshake. Steering is a current value rather
        // than a replay queue, and a stop supersedes any unread movement.
        private void Publish(CastEvent value)
        {
            lock (inbox)
            {
                if (value.Kind == "AXIS")
                {
                    long arrival = Now;
                    if (latestAxis is not CastEvent prior || !prior.Tracked || !value.Tracked ||
                        arrival - receivedAt >= BlueControl.StaleMs ||
                        value.TimeMs - prior.TimeMs >= BlueControl.StaleMs)
                    {
                        firstAt = arrival;
                        firstSource = value.TimeMs;
                    }
                    receivedAt = arrival;
                    latestAxis = value;
                }
                else
                {
                    latestAxis = null;
                    inbox.Enqueue((value, Now));
                }
            }
        }

        internal bool TryTake(out CastEvent value, out long arrival)
        {
            lock (inbox)
            {
                if (inbox.TryDequeue(out var item))
                {
                    (value, arrival) = item;
                    return true;
                }
                value = default;
                arrival = receivedAt;
                if (!latestAxis.HasValue) return false;
                value = latestAxis.Value;
                latestAxis = null;
                return true;
            }
        }

        internal bool ResumeBlue(BlueControl ball, long now)
        {
            lock (inbox)
            {
                if (inbox.Count != 0 || latestAxis is not CastEvent newest ||
                    !ball.Resume(newest, now, firstAt, receivedAt, firstSource)) return false;
                latestAxis = null;
                return true;
            }
        }

        internal async Task StopAsync()
        {
            try
            {
                await deadline.CancelAsync().ConfigureAwait(false);
                await worker.ConfigureAwait(false);
            }
            finally { deadline.Dispose(); }
        }

        private async Task RunAsync(int port, string key)
        {
            try
            {
                var token = deadline.Token;
                using var client = new TcpClient(AddressFamily.InterNetwork) { NoDelay = true };
                await client.ConnectAsync(IPAddress.Loopback, port, token).ConfigureAwait(false);
                using var stream = client.GetStream();
                string id = Guid.NewGuid().ToString("N");
                string verb = key == null ? "BEGIN" : "WATCH " + key;
                byte[] request = Encoding.ASCII.GetBytes($"FOCUS/2 {id} 0 {verb}\n");
                await stream.WriteAsync(request, token).ConfigureAwait(false);

                byte[] chunk = new byte[256], line = new byte[160];
                int used = 0, seq = 1, castMs = 0, lastMs = 0;
                CastEvent locked = default;
                while (true)
                {
                    int n = await stream.ReadAsync(chunk, token).ConfigureAwait(false);
                    if (n == 0)
                    {
                        Publish(new CastEvent("ERROR"));
                        return;
                    }
                    for (int i = 0; i < n; ++i)
                    {
                        byte b = chunk[i];
                        if (b != '\n')
                        {
                            if (used == line.Length || b < 32 || b > 126)
                                throw new IOException("Invalid FOCUS/2 frame.");
                            line[used++] = b;
                            continue;
                        }
                        var reply = Parse(Encoding.ASCII.GetString(line, 0, used), id, seq, locked, castMs, lastMs);
                        token.ThrowIfCancellationRequested();
                        if (key != null)
                        {
                            // Only a matching READY opens an idle watch. A charge
                            // and a launched Blue keep the same finite bounds.
                            if (reply.Kind == "READY") deadline.CancelAfter(Timeout.Infinite);
                            if (reply.Kind == "LOCK")
                            {
                                if (reply.TimeMs != 0) throw new IOException("Bad WATCH time origin.");
                                deadline.CancelAfter(PracticeTrial.WindowMs + 500);
                            }
                        }
                        Publish(reply);
                        if (reply.Kind is "CANCEL" or "ERROR" or "END") return;
                        if (reply.Kind == "LOCK") locked = reply;
                        if (reply.Kind == "CAST")
                        {
                            if (reply.Skill != PracticeSkill.Blue) return;
                            castMs = reply.TimeMs;
                            // Reset only at release. AXIS traffic never extends the limit.
                            deadline.CancelAfter(ControlMs + 500);
                        }
                        lastMs = reply.TimeMs;
                        used = 0;
                        ++seq;
                    }
                }
            }
            catch (Exception e) when (e is IOException or SocketException or OperationCanceledException
                                      or ObjectDisposedException)
            {
                // A locally cancelled session is already detached. Its messages
                // cannot be observed, while a live timeout must reach the game.
                Publish(new CastEvent("ERROR"));
            }
        }
    }

    private static bool Milliseconds(string text, out int ms) =>
        int.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out ms)
        && (text.Length == 1 || text[0] != '0');

    private static bool AxisValue(string text, out int axis) =>
        int.TryParse(text, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out axis)
        && axis is >= -1000 and <= 1000 && text == axis.ToString(CultureInfo.InvariantCulture);

    private static CastEvent Parse(string line, string id, int seq, CastEvent locked, int castMs, int lastMs)
    {
        string[] f = line.Split(' '); // Keep empty fields to reject extra spaces.
        if (f.Length < 4 || f[0] != "FOCUS/2" || f[1] != id
            || f[2] != seq.ToString(CultureInfo.InvariantCulture))
            throw new IOException("Unexpected FOCUS/2 header.");
        if (f.Length == 4 && f[3] is "CANCEL" or "ERROR") return new CastEvent(f[3]);
        if (seq == 1 && f.Length == 4 && f[3] == "READY") return new CastEvent("READY");
        if (f.Length < 6 || !Milliseconds(f[5], out int time))
            throw new IOException("Invalid FOCUS/2 event.");
        var skill = f[4] switch
        {
            "red" => PracticeSkill.Red,
            "purple" => PracticeSkill.Purple,
            "blue" => PracticeSkill.Blue,
            "void" => PracticeSkill.Void,
            _ => throw new IOException("Unknown FOCUS/2 skill.")
        };
        if (seq == 2 && f.Length == 6 && f[3] == "LOCK" && time < 4000)
            return new CastEvent("LOCK", time, Skill: skill);
        if (seq == 3 && f.Length == 7 && f[3] == "CAST" && skill == locked.Skill
            && Milliseconds(f[6], out int charge)
            && (skill != PracticeSkill.Void || charge >= DomainField.HoldMs)
            && time - locked.TimeMs < 4000 && time - locked.TimeMs >= charge)
            return new CastEvent("CAST", time, charge, skill);
        if (seq >= 4 && skill == PracticeSkill.Blue && locked.Skill == skill
            && time > lastMs && time - castMs <= ControlMs)
        {
            if (f.Length == 6 && f[3] == "END") return new CastEvent("END", time, Skill: skill);
            if (f.Length == 8 && f[3] == "AXIS" && time - castMs < ControlMs
                && AxisValue(f[6], out int axis) && (f[7] == "1" || (f[7] == "0" && axis == 0)))
                return new CastEvent("AXIS", time, Skill: skill, Axis: axis, Tracked: f[7] == "1");
        }
        throw new IOException("Invalid FOCUS/2 practice event.");
    }
}
