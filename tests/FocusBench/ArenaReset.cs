using System;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ID;
using Terraria.ModLoader;
using FocusProbe;

namespace FocusBench;

public sealed class ReturnCommand : ModCommand
{
    public override CommandType Type=>CommandType.Chat;
    public override string Command=>"focusreset";
    public override string Usage=>"/focusreset";
    public override string Description=>"回到天台起点并恢复三个练习靶";
    public override void Action(CommandCaller caller,string input,string[] args)
    {
        if (!Main.dedServ && Main.netMode==NetmodeID.SinglePlayer && !Main.gameMenu)
            ModContent.GetInstance<TestSession>().ReturnToLane();
    }
}

public sealed partial class TestSession
{
    private void CheckDrop()
    {
        if (mode!="gesture-range" || stage!=10 || Main.LocalPlayer.dead)return;
        var d=Main.LocalPlayer.MountedCenter-laneOrigin;
        if(d.Y>112 || d.X < -711 || d.X>1385)ReturnToLane();
    }
    internal void ReturnToLane()
    {
        if(!IsTest || Main.gameMenu || Main.worldName!=TestName || Main.LocalPlayer.dead ||
           Main.netMode!=NetmodeID.SinglePlayer || meleeTargets==null || mode is not ("gesture-test" or "gesture-range"))return;
        var f=ModContent.GetInstance<FocusSystem>();
        var p=Main.LocalPlayer;
        if(f.LivePracticeEnabled) f.ToggleLivePractice();
        if(f.PracticeEnabled)return;
        p.statLife=p.statLifeMax2;
        p.immune=false;p.immuneTime=0;
        p.Center=laneOrigin;
        p.velocity=Vector2.Zero;
        p.fallStart=(int)(p.position.Y/16);
        p.ChangeDir(1);
        for (int i=0;i<meleeTargets.Length;i++)
        {
            var old=meleeTargets[i];
            if (old!=null && old.active && Main.npc[old.whoAmI]==old && old.type==NPCID.BlueSlime &&
                old.aiStyle==-1 && !old.friendly && old.noGravity && old.damage==0)old.active=false;
            meleeTargets[i]=NewBattleTarget(i);
        }
        Array.Clear(cooldown);
        priorHits=priorKills=0;
        f.StartLivePractice(meleeTargets);
        Log("arena reset");
    }
    // A build with no dialogue still has all 25 impact sounds. Check the
    // declared local pack independently of what the sound loader reports.
    private static int ExpectedLines(int withDialogue)
    {
        string dir=Environment.GetEnvironmentVariable("FOCUS_VOICE_ROOT");
        if(string.IsNullOrEmpty(dir) || !System.IO.Directory.Exists(dir))return 0;
        int count=0;
        foreach(string skill in new[]{"Red","Blue","Purple","Void"})
        foreach(string phase in new[]{"Lock","Cast"})
            if(System.IO.File.Exists(System.IO.Path.Combine(dir,skill+phase+".wav")))count++;
        if(count!=0 && count!=8)
            throw new InvalidOperationException($"Incomplete local dialogue for scripted check: {count}/8");
        return count==8 ? withDialogue : 0;
    }
    private void CheckReset(FocusSystem f)
    {
        ReturnToLane();
        if(!f.BattleActive || !f.LiveReady || !f.MeleeMode || f.BattleHits!=0 || f.MeleeChain!=0 ||
            f.InkShots!=0 || f.MeleeStage!="Idle" || f.ImpactCount!=0 || f.SoundFailures!=0 ||
            f.SampleCount!=ExpectedLines(8) || Vector2.Distance(Main.LocalPlayer.MountedCenter,laneOrigin)>1)
            throw new InvalidOperationException($"Failed to restore the isolated lane. voices={f.SampleCount}/{ExpectedLines(8)}, audioErrors={f.SoundFailures}, ready={f.LiveReady}");
        foreach(var n in meleeTargets)
            if(!n.active || n.life!=n.lifeMax)throw new InvalidOperationException("Target revival failed");
        Log("PASS arena reset");
    }
}
