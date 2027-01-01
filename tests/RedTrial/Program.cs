using System.Net;
using System.Net.Sockets;
using System.Numerics;
using System.Runtime.CompilerServices;
using System.Text;
using FocusProbe;

// A test executable with no game, camera, Python or NuGet package dependencies.
internal static partial class Program
{
    private static readonly TimeSpan Limit = TimeSpan.FromSeconds(3);
    private static readonly CastEvent Ready = new("READY"), Locked = new("LOCK", 300);
    private static readonly CastEvent Cast = new("CAST", 500, 200), Error = new("ERROR");
    private static int count;

    private static void Check(bool ok, [CallerArgumentExpression("ok")] string expression = null)
    {
        if (!ok) throw new InvalidOperationException(expression);
    }

    private static void Passed(string name) => Console.WriteLine($"ok {++count} - {name}");
    private static Contact Empty(Vector2 pos) => Contact.None;

    private static PracticeTrial Charging()
    {
        var t = new PracticeTrial();
        Check(t.CanStart && t.Begin(0) && t.Focusing && !t.Begin(1));
        t.Accept(Ready, 10, default);
        t.Accept(Locked, 300, default);
        Check(t.Stage == CastStage.Charging && t.Glow(300) == 0 && t.Glow(300 + PracticeTrial.FullMs) == 1);
        return t;
    }

    private static PracticeTrial Pending()
    {
        var t = Charging();
        t.Accept(Cast, 500, Vector2.UnitX);
        Check(t.Stage == CastStage.Pending && !t.Focusing && t.Energy == 1 && t.Shots == 0);
        return t;
    }

    private static void NoLaunch(PracticeTrial t, long now = 501, bool allowed = true, Vector2 origin = default)
    {
        t.WorldStep(now, allowed, origin, _ => throw new Exception("Unexpected collision query"));
        Check(t.CanStart && t.Shots == 0 && t.Impacts == 0 && t.Energy == 1 && !t.Focusing);
    }

    private static void StateMachine()
    {
        var t = Pending();
        t.Cancel();
        t.Accept(Cast, 501, Vector2.UnitX);
        NoLaunch(t);
        NoLaunch(Pending(), allowed: false);
        NoLaunch(Pending(), origin: new Vector2(float.NaN, 0));
        foreach (string stop in new[] { "CANCEL", "ERROR" })
        {
            t = Pending();
            t.Accept(new CastEvent(stop), 501, default);
            NoLaunch(t);
        }
        Passed("cancel, late cast, focus loss, invalid origin and peer abort before commit");

        foreach (var aim in new[] { Vector2.Zero, new Vector2(float.NaN, 1), new Vector2(0, float.PositiveInfinity) })
        {
            t = Charging();
            t.Accept(Cast, 500, aim);
            NoLaunch(t);
        }
        foreach (var invalid in new[] { Ready, Locked, new CastEvent("CAST", 299, 0),
                                       new CastEvent("CAST", 500, 201), new CastEvent("CAST", 551, 10) })
        {
            t = Charging();
            t.Accept(invalid, 500, Vector2.UnitX);
            NoLaunch(t);
        }
        Passed("invalid aim, wrong state, negative elapsed, excessive charge and future timestamp");

        t = new PracticeTrial();
        Check(t.Begin(0));
        t.Accept(Ready, 0, default);
        t.Accept(new CastEvent("LOCK", 3999), 4000, default);
        NoLaunch(t, 4000);
        t = Charging();
        t.Accept(new CastEvent("CAST", 4299, 3999), 4300, Vector2.UnitX);
        NoLaunch(t, 4300);
        NoLaunch(Pending(), 750);
        t = new PracticeTrial();
        Check(t.Begin(0));
        t.Accept(Ready, 0, default);
        t.Accept(new CastEvent("LOCK", 3999), 3999, default);
        t.Accept(new CastEvent("CAST", 7998, 3999), 7998, new Vector2(3, 4));
        t.WorldStep(8247, true, Vector2.Zero, Empty);
        Check(t.Shots == 1 && t.Flight.Power == 1 && t.Flight.Direction == new Vector2(.6f, .8f));
        Passed("separate 4000 ms wait and charge budgets, 250 ms commit deadline");

        t = Pending();
        t.Accept(Cast, 501, -Vector2.UnitX);
        t.WorldStep(502, true, Vector2.Zero, p => p.X >= 10 ? Contact.Enemy : Contact.None);
        Check(t.Shots == 1 && t.Energy == 0 && !t.Begin(503));
        Check(t.Flight.Direction == Vector2.UnitX && t.Flight.Impact == Contact.Enemy && t.Impacts == 1);
        Check(Math.Abs(t.Flight.Power - 200f / PracticeTrial.FullMs) < .0001f);
        t.Accept(Cast, 503, -Vector2.UnitX);
        for (int i = 1; i <= PracticeTrial.RechargeTicks; ++i)
        {
            Check(!t.CanStart && t.Energy < 1);
            t.WorldStep(503 + i, true, Vector2.Zero, _ => throw new Exception("Repeated impact"));
        }
        Check(t.CanStart && t.Shots == 1 && t.Impacts == 1 && t.Energy == 1 && t.Flight == null);
        t.Clear();
        Check(t.Shots == 0 && t.Impacts == 0 && t.CanStart);
        Passed("one debit, fixed release aim, duplicate suppression and world-tick recharge");

        var quick = new RedFlight(Vector2.Zero, Vector2.UnitX, 0);
        var full = new RedFlight(Vector2.Zero, Vector2.UnitX, 1);
        Check(full.Radius > quick.Radius);
        Check(quick.Step(p => p.X == 2 ? Contact.Wall : Contact.Enemy));
        Check(quick.Impact == Contact.Wall && quick.Distance == 2);
        Check(!full.Step(Empty) && full.Distance == RedFlight.Speed);
        Check(full.Step(p => p.X >= 50 ? Contact.Wall : p.X >= 44 ? Contact.Enemy : Contact.None));
        Check(full.Impact == Contact.Enemy && full.Distance == 44);
        Passed("quick vs full burst, swept muzzle and nearest target before wall");

        var flight = new RedFlight(new Vector2(8, 6), -Vector2.UnitY, 1);
        int impacts = 0;
        for (int i = 0; i < 100; ++i) if (flight.Step(Empty)) ++impacts;
        Check(flight.Impact == Contact.Range && flight.Distance == RedFlight.Range && impacts == 1);
        Check(flight.Center == new Vector2(8, 6 - RedFlight.Range) && flight.Finished && flight.Progress == 1);
        Passed("maximum travel, single impact and bounded burst lifetime");
    }

    private static async Task<string> Request(TcpClient peer)
    {
        var reader = new StreamReader(peer.GetStream(), Encoding.ASCII, false, 256, leaveOpen: true);
        using (reader)
        {
            var fields = (await reader.ReadLineAsync().WaitAsync(Limit)).Split(' ');
            Check(fields.Length == 4 && fields[0] == "FOCUS/2" && fields[2] == "0" && fields[3] == "BEGIN");
            Check(Guid.TryParseExact(fields[1], "N", out var id) && fields[1] == id.ToString("N"));
            return fields[1];
        }
    }

    private static async Task Expect(PracticeBridge bridge, params CastEvent[] replies)
    {
        using var timeout = new CancellationTokenSource(Limit);
        foreach (CastEvent expected in replies)
        {
            CastEvent actual;
            while (!bridge.TryTake(out actual)) await Task.Delay(2, timeout.Token);
            Check(actual == expected);
        }
        Check(!bridge.TryTake(out _));
    }

    private static async Task Wire()
    {
        using var server = new TcpListener(IPAddress.Loopback, 0);
        server.Start();
        using var bridge = new PracticeBridge(((IPEndPoint)server.LocalEndpoint).Port);

        async Task Reply(string name, string message, params CastEvent[] expected)
        {
            bridge.Begin();
            using var peer = await server.AcceptTcpClientAsync().WaitAsync(Limit);
            string id = await Request(peer);
            var stream = peer.GetStream();
            foreach (string chunk in message.Replace("@", $"FOCUS/2 {id} ").Split('|'))
            {
                await stream.WriteAsync(Encoding.ASCII.GetBytes(chunk));
                if (message.Contains('|')) await Task.Delay(5);
            }
            peer.Client.Shutdown(SocketShutdown.Send);
            await Expect(bridge, expected);
            Passed(name);
        }

        const string ready = "@1 READY\n", locked = ready + "@2 LOCK red 300\n";
        const string cast = "@3 CAST red 500 200\n";
        await Reply("fragmented header and coalesced messages", "@1 RE|ADY\n@2 LOCK red 300\n" + cast,
                    Ready, Locked, Cast);
        await Reply("finish on first CAST", locked + cast + cast, Ready, Locked, Cast);
        const string purpleLock = ready + "@2 LOCK purple 300\n";
        const string purpleCast = "@3 CAST purple 500 200\n";
        var purple = new CastEvent("LOCK", 300, Skill: PracticeSkill.Purple);
        await Reply("purple lock and cast", purpleLock + purpleCast,
                    Ready, purple, new CastEvent("CAST", 500, 200, PracticeSkill.Purple));
        await Reply("red lock cannot release purple", locked + purpleCast, Ready, Locked, Error);
        await Reply("purple lock cannot release red", purpleLock + cast, Ready, purple, Error);
        await Reply("unsupported cast after purple lock", purpleLock + "@3 CAST unknown 500 200\n", Ready, purple, Error);
        await Reply("purple lock cancellation", purpleLock + "@3 CANCEL\n", Ready, purple, new CastEvent("CANCEL"));
        await Reply("purple lock error", purpleLock + "@3 ERROR\n", Ready, purple, Error);
        await Reply("wrong ID", "FOCUS/2 wrong 1 READY\n", Error);
        await Reply("reject FOCUS/1", "FOCUS/1 READY\n", Error);
        await Reply("reordered reply", ready + cast, Ready, Error);
        await Reply("duplicate LOCK", locked + "@2 LOCK red 300\n", Ready, Locked, Error);
        await Reply("wrong skill", ready + "@2 LOCK unknown 300\n", Ready, Error);
        await Reply("negative lock", ready + "@2 LOCK red -1\n", Ready, Error);
        await Reply("negative charge", locked + "@3 CAST red 500 -1\n", Ready, Locked, Error);
        await Reply("excess charge", locked + "@3 CAST red 500 201\n", Ready, Locked, Error);
        await Reply("lock timeout", ready + "@2 LOCK red 4000\n", Ready, Error);
        await Reply("cast timeout", locked + "@3 CAST red 4300 1\n", Ready, Locked, Error);
        await Reply("just before deadline", ready + "@2 LOCK red 3999\n@3 CAST red 7998 3999\n",
                    Ready, new CastEvent("LOCK", 3999), new CastEvent("CAST", 7998, 3999));
        await Reply("extra whitespace", "@1  READY\n", Error);
        await Reply("oversized message", new string('a', 161), Error);
        await Reply("partial EOF", locked + "@3 CAST", Ready, Locked, Error);
        await Reply("peer cancel", locked + "@3 CANCEL\n", Ready, Locked, new CastEvent("CANCEL"));
        await Reply("peer error", ready + "@2 ERROR\n", Ready, Error);
        await DomainWire(Reply);

        bridge.Begin();
        using var old = await server.AcceptTcpClientAsync().WaitAsync(Limit);
        string oldId = await Request(old);
        await old.GetStream().WriteAsync(Encoding.ASCII.GetBytes(locked.Replace("@", $"FOCUS/2 {oldId} ")));
        await Expect(bridge, Ready, Locked);
        await old.GetStream().WriteAsync(Encoding.ASCII.GetBytes(cast.Replace("@", $"FOCUS/2 {oldId} ")));
        bridge.Cancel();
        Check(!bridge.TryTake(out _));
        bridge.Begin();
        using var fresh = await server.AcceptTcpClientAsync().WaitAsync(Limit);
        string freshId = await Request(fresh);
        Check(oldId != freshId);
        await fresh.GetStream().WriteAsync(Encoding.ASCII.GetBytes($"FOCUS/2 {freshId} 1 CANCEL\n"));
        await Expect(bridge, new CastEvent("CANCEL"));
        Passed("cancel detaches a queued or in-flight CAST and next request rotates ID");
    }

    private static async Task Main()
    {
        StateMachine();
        PurpleCases();
        PowerCases();
        BlueCases();
        DomainCases();
        LiveCases();
        GuardCases();
        await Wire();
        await BlueWire();
        await WatchCases();
        Console.WriteLine($"{count} groups passed");
    }
}
