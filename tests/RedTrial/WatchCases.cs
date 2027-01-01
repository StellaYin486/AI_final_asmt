using System.Net;
using System.Net.Sockets;
using System.Numerics;
using System.Text;
using FocusProbe;

internal static partial class Program
{
    private static async Task WatchCases()
    {
        var idle = new PracticeTrial();
        long tick = 3_600_000;
        var red = new CastEvent("LOCK", 0, Skill: PracticeSkill.Red);
        Check(!idle.LockFromWatch(red, tick, tick+181));
        Check(!idle.LockFromWatch(red, tick+1, tick));
        Check(!idle.LockFromWatch(Locked, tick, tick));
        Check(!idle.LockFromWatch(Ready, tick, tick));
        Check(!idle.LockFromWatch(red with { Skill = (PracticeSkill)9000 }, tick, tick));
        Check(!idle.Busy && idle.CanStartLive && !idle.Focusing);
        Check(idle.LockFromWatch(red, tick, tick+8));
        Check(!idle.LockFromWatch(red, tick, tick+10));
        Check(idle.Stage==CastStage.Charging && idle.CurrentSkill==PracticeSkill.Red);
        idle.Accept(new CastEvent("CAST", 624, 509), tick+630, Vector2.UnitX);
        Check(idle.Stage==CastStage.Pending);
        idle.Cancel();
        NoLaunch(idle,tick+640);
        Check(idle.LockFromWatch(red, tick+1000, tick+1000));
        Check(idle.Expired(tick+5000));
        idle.Cancel();
        Check(idle.LockFromWatch(red, tick+6000, tick+6000));
        idle.Accept(new CastEvent("CAST", 800, 750), tick+6800, Vector2.UnitX);
        idle.WorldStep(tick+6805,true,Vector2.Zero,Empty);
        Check(idle.Shots==1 && !idle.Busy && idle.CanStartLive);
        Passed("WATCH has no pre-lock combat state, rejects stale LOCK and revokes pending casts");

        const string key="0123456789abcdef0123456789abcdef";
        using var server=new TcpListener(IPAddress.Loopback,0);
        server.Start();
        using var bridge=new PracticeBridge(((IPEndPoint)server.LocalEndpoint).Port);
        foreach(var invalid in new[] {"",key+"0",key.ToUpper(),key[..31]+"\n"})
        {
            try { bridge.Watch(invalid); throw new Exception("Accepted bad key"); }
            catch (ArgumentException) { }
        }
        async Task<string> Header(TcpClient peer)
        {
            using var rd=new StreamReader(peer.GetStream(),Encoding.ASCII,false,256,true);
            string[] f=(await rd.ReadLineAsync().WaitAsync(Limit)).Split(' ');
            Check(f.Length==5 && f[0]=="FOCUS/2" && f[2]=="0" && f[3]=="WATCH" && f[4]==key);
            Check(Guid.TryParseExact(f[1],"N",out _));
            return f[1];
        }
        async Task Emit(TcpClient peer,string id,string text) =>
            await peer.GetStream().WriteAsync(Encoding.ASCII.GetBytes(text.Replace("@",$"FOCUS/2 {id} ")));
        bridge.Watch(key);
        using var old=await server.AcceptTcpClientAsync().WaitAsync(Limit);
        string first=await Header(old);
        await Emit(old,first,"@1 READY\n");
        await Expect(bridge,Ready);
        await Emit(old,first,"@2 LOCK red 0\n@3 CAST red 500 200\n");
        bridge.Cancel();
        Check(!bridge.TryTake(out _));
        bridge.Watch(key);
        using var invalidPeer=await server.AcceptTcpClientAsync().WaitAsync(Limit);
        string other=await Header(invalidPeer);
        Check(first!=other);
        await Emit(invalidPeer,other,"@1 READY\n@2 LOCK void 850\n");
        await Expect(bridge,Ready,Error);
        bridge.Watch(key);
        using var fresh=await server.AcceptTcpClientAsync().WaitAsync(Limit);
        string last=await Header(fresh);
        await Emit(fresh,last,"@1 READY\n@2 LOCK red 0\n@3 CAST red 500 200\n");
        await Expect(bridge, Ready, red, Cast);
        Passed("WATCH capability, lock-based timing and pause/resume reject late packets");
    }
}
