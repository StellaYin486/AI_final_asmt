using System;
using System.Collections.Concurrent;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace FocusProbe;

// One TCP connection and one private inbox per focus window. No game API calls
// are made from the worker. The game thread polls TryTake during input updates.
internal sealed class FocusBridge : IDisposable
{
    private readonly object gate = new();
    private Session current;
    private bool disposed;

    public void Begin()
    {
        Session old;
        lock (gate)
        {
            if (disposed) return;
            old = current;
            current = new Session();
        }
        if (old != null) _ = old.StopAsync();
    }

    public bool TryTake(out string status)
    {
        lock (gate)
        {
            status = null;
            return current != null && current.Inbox.TryDequeue(out status);
        }
    }

    public void Cancel() => Detach(false);
    public void Dispose() => Detach(true);

    private void Detach(bool dispose)
    {
        Session old;
        lock (gate)
        {
            disposed |= dispose;
            old = current;
            current = null; // Late replies can only reach the detached inbox.
        }
        if (old != null) _ = old.StopAsync();
    }

    private sealed class Session
    {
        internal readonly ConcurrentQueue<string> Inbox = new();
        private readonly CancellationTokenSource stop = new();
        private readonly Task worker;

        internal Session() => worker = Task.Run(RunAsync);

        internal async Task StopAsync()
        {
            await stop.CancelAsync().ConfigureAwait(false);
            try { await worker.ConfigureAwait(false); }
            finally { stop.Dispose(); }
        }

        private async Task RunAsync()
        {
            try
            {
                // Let a cold camera use the whole 4 s game window. The extra
                // half second only bounds a worker if the game stops polling.
                using var deadline = CancellationTokenSource.CreateLinkedTokenSource(stop.Token);
                deadline.CancelAfter(4500);
                var token = deadline.Token;
                using var client = new TcpClient(AddressFamily.InterNetwork) { NoDelay = true };
                await client.ConnectAsync(IPAddress.Loopback, 47653, token).ConfigureAwait(false);
                using var stream = client.GetStream();
                string id = Guid.NewGuid().ToString("N");
                byte[] request = Encoding.ASCII.GetBytes($"FOCUS/1 {id}\n");
                await stream.WriteAsync(request, token).ConfigureAwait(false);

                // TCP can split one line or deliver several together. Cap the
                // line length and emit at most one READY and one terminal reply.
                byte[] chunk = new byte[256], line = new byte[64];
                int used = 0;
                bool ready = false;
                while (true)
                {
                    token.ThrowIfCancellationRequested();
                    int count = await stream.ReadAsync(chunk, token).ConfigureAwait(false);
                    if (count == 0) throw new EndOfStreamException();
                    for (int i = 0; i < count; i++)
                    {
                        if (chunk[i] != '\n')
                        {
                            if (used == line.Length) throw new IOException("Focus reply too long.");
                            line[used++] = chunk[i];
                            continue;
                        }
                        string reply = Encoding.ASCII.GetString(line, 0, used).TrimEnd('\r');
                        used = 0;
                        if (!ready && reply == "READY " + id)
                        {
                            ready = true;
                            Inbox.Enqueue("READY");
                        }
                        else if (reply == "ERROR " + id || (ready && reply == "HAND " + id))
                        {
                            Inbox.Enqueue(reply.StartsWith("HAND ", StringComparison.Ordinal) ? "HAND" : "ERROR");
                            return;
                        }
                    }
                }
            }
            catch (Exception e) when (e is IOException or SocketException or OperationCanceledException or ObjectDisposedException)
            {
                if (!stop.IsCancellationRequested) Inbox.Enqueue("OFFLINE");
            }
        }
    }
}
