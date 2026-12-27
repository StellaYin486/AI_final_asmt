using System.Net;
using System.Net.Sockets;
using System.Text;
using FocusProbe;

internal static partial class Program
{
    private static async Task BlueWire()
    {
        const PracticeSkill blue = PracticeSkill.Blue;
        const string locked = "@1 READY\n@2 LOCK blue 300\n";
        const string opened = locked + "@3 CAST blue 500 200\n";
        var blueLock = new CastEvent("LOCK", 300, Skill: blue);
        var blueCast = new CastEvent("CAST", 500, 200, blue);
        using var server = new TcpListener(IPAddress.Loopback, 0);
        server.Start();
        using var bridge = new PracticeBridge(((IPEndPoint)server.LocalEndpoint).Port);

        static Task Send(TcpClient peer, string id, string text) =>
            peer.GetStream().WriteAsync(Encoding.ASCII.GetBytes(text.Replace("@", $"FOCUS/2 {id} "))).AsTask();

        async Task Exchange(string message, params CastEvent[] expected)
        {
            bridge.Begin();
            using var peer = await server.AcceptTcpClientAsync().WaitAsync(Limit);
            await Send(peer, await Request(peer), message);
            var stream = peer.GetStream();
            peer.Client.Shutdown(SocketShutdown.Send);
            // Wait for terminal handling before polling, even when the TCP stack
            // delivered the control stream as several separate reads.
            Check(await stream.ReadAsync(new byte[1]).AsTask().WaitAsync(Limit) == 0);
            await Expect(bridge, expected);
        }

        bridge.Begin();
        using (var peer = await server.AcceptTcpClientAsync().WaitAsync(Limit))
        {
            string id = await Request(peer);
            await Send(peer, id, opened);
            await Expect(bridge, Ready, blueLock, blueCast);
            await Send(peer, id, "@4 AXIS blue 531 -1000 1\n");
            await Expect(bridge, new CastEvent("AXIS", 531, Skill: blue, Axis: -1000, Tracked: true));
            await Send(peer, id, "@5 AXIS blue 9999 0 0\n");
            await Expect(bridge, new CastEvent("AXIS", 9999, Skill: blue));
            await Send(peer, id, "@6 AXIS blue 10102 0 1\n");
            await Expect(bridge, new CastEvent("AXIS", 10102, Skill: blue, Tracked: true));
            await Send(peer, id, "@7 AXIS blue 12499 1000 1\n");
            await Expect(bridge, new CastEvent("AXIS", 12499, Skill: blue, Axis: 1000, Tracked: true));
            await Send(peer, id, "@8 END blue 12500\n");
            await Expect(bridge, new CastEvent("END", 12500, Skill: blue));
        }
        Passed("blue stays connected after CAST, both extrema, loss, tracked neutral and 12 s END");

        bridge.Begin();
        using (var peer = await server.AcceptTcpClientAsync().WaitAsync(Limit))
        {
            string id = await Request(peer);
            await Send(peer, id, opened);
            await Expect(bridge, Ready, blueLock, blueCast);
            long began=PracticeBridge.Now;
            var ball=new BlueControl(500,began);
            ball.Launch(System.Numerics.Vector2.Zero,1);
            for(int k=0;k<12;k++)
            {
                await Task.Delay(33);
                int ms=500+(int)(PracticeBridge.Now-began);
                await Send(peer,id,$"@{k+4} AXIS blue {ms} -800 1\n");
            }
            await Task.Delay(12);
            Check(ball.Expired(PracticeBridge.Now));
            Check(bridge.ResumeBlue(ball,PracticeBridge.Now));
            Check(!ball.Expired(PracticeBridge.Now) && ball.Axis(PracticeBridge.Now)==-.8f);
            Check(!bridge.TryTake(out _));
            await Send(peer,id,"@16 END blue 12500\n");
            await Expect(bridge,new CastEvent("END",12500,Skill:blue));
            Check(!bridge.ResumeBlue(ball,PracticeBridge.Now));
        }
        Passed("blue reader coalesces real loopback steering through a paused consumer and honours END");

        var burst = new StringBuilder(opened);
        for (int i = 0; i < 250; ++i) burst.Append($"@{4 + i} AXIS blue {501 + i} -17 1\n");
        await Exchange(burst + "@254 END blue 751\n", Ready, blueLock, blueCast,
                       new CastEvent("END", 751, Skill: blue));
        await Exchange(burst.ToString(), Ready, blueLock, blueCast, Error);
        await Exchange(opened + "@4 CANCEL\n", Ready, blueLock, blueCast, new CastEvent("CANCEL"));
        await Exchange(opened + "@4 ERROR\n", Ready, blueLock, blueCast, Error);
        Passed("blue stop discards stale steering on END, EOF, CANCEL and ERROR");

        await Exchange(locked + "@3 AXIS blue 490 10 1\n", Ready, blueLock, Error);
        await Exchange(locked + "@3 END blue 490\n", Ready, blueLock, Error);
        await Exchange(locked + "@3 CAST red 500 200\n", Ready, blueLock, Error);
        foreach (string bad in new[] { "@4 AXIS purple 550 6 1", "@4 END red 560", "@4 CAST blue 600 300",
                                      "@4 END blue 800 0", "@5 AXIS blue 550 6 1", "@3 END blue 650" })
            await Exchange(opened + bad + "\n", Ready, blueLock, blueCast, Error);
        Passed("blue rejects control before CAST, mixed skills, invalid fields and sequence gaps");

        foreach (string bad in new[] { "-1001 1", "1001 1", "1 0", "0 2", "1.0 1", "-0 0", "01 1", "1" })
            await Exchange(opened + $"@4 AXIS blue 550 {bad}\n", Ready, blueLock, blueCast, Error);
        Passed("blue rejects invalid integers, invalid tracking flags and movement during loss");

        foreach (string bad in new[] { "@4 AXIS blue 500 0 1", "@4 AXIS blue 12500 0 1",
                                      "@4 END blue 12501", "@4 END blue 499" })
            await Exchange(opened + bad + "\n", Ready, blueLock, blueCast, Error);
        const string moved = opened + "@4 AXIS blue 900 20 1\n";
        foreach (string bad in new[] { "@4 AXIS blue 901 10 1", "@5 AXIS blue 900 10 1", "@5 END blue 899" })
            await Exchange(moved + bad + "\n", Ready, blueLock, blueCast, Error);
        Passed("blue rejects timestamps outside the control window, repeats and backwards movement time");
    }
}
