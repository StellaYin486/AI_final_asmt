using System;
using Terraria;
using Terraria.GameInput;
using Terraria.ModLoader;
using Terraria.ID;
using FocusProbe;

namespace FocusBench;

public sealed class DuelCommand : ModCommand
{
    public override CommandType Type=>CommandType.Chat;
    public override string Command=>"duel";
    public override string Usage=>"/duel [hard]";
    public override string Description=>"天台决战 · 加 hard 挑战高压档";
    public override void Action(CommandCaller caller,string input,string[] args)
    {
        if(!Main.dedServ && !Main.gameMenu && Main.netMode==NetmodeID.SinglePlayer)
            ModContent.GetInstance<TestSession>().RequestMatch(args.Length==1 && args[0]=="hard");
    }
}

public sealed partial class TestSession
{
    private ModKeybind challenge;
    private bool queuedMatch,highSetting,keyReady;
    private int fatigue;
    private string lastMatch;
    private readonly string entry=Environment.GetEnvironmentVariable("FOCUS_DUEL")??"";
    private readonly string script=Environment.GetEnvironmentVariable("FOCUS_DUEL_TEST")??"";
    private bool ScriptedMatch=>mode=="gesture-test" && script is "1" or "2" or "3" or "4" or "5" or "6";
    private bool InMatchProfile=>mode is "gesture-range" or "gesture-test" && IsTest &&
        !Main.gameMenu && Main.worldName==TestName && Main.netMode==NetmodeID.SinglePlayer &&
        !Main.LocalPlayer.dead && Main.LocalPlayer.active;
    public void RequestMatch(bool high)
    {
        if(!InMatchProfile || stage!=10 || !ManualRange)return;
        queuedMatch=true;highSetting=high;
    }
    private void DuelInput()
    {
        if(challenge==null || (stage!=10 && stage!=9) || !InMatchProfile || !Main.instance.IsActive)return;
        if(!keyReady)
        {
            keyReady=true;
            var keys=challenge.GetAssignedKeys();
            var layout=PlayerInput.CurrentProfile.InputModes[InputMode.Keyboard].KeyStatus;
            if(keys.Count==0 && !System.Linq.Enumerable.Any(layout.Values,x=>x.Contains("K")))keys.Add("K");
            Log("duel binding="+string.Join(",",keys));
        }
        if(!challenge.JustPressed || Main.drawingPlayerChat || Main.ingameOptionsWindow ||
            Main.LocalPlayer.mouseInterface || Main.playerInventory || Main.editChest || Main.editSign || Main.mapFullscreen)return;
        var f=ModContent.GetInstance<FocusSystem>();
        if(f.DuelActive && (!f.DuelEnded || f.DuelAge<26))return;
        queuedMatch=true;
    }
    private void FlushMatch()
    {
        if(!queuedMatch || !InMatchProfile)return;
        queuedMatch=false;
        var f=ModContent.GetInstance<FocusSystem>();
        ReturnToLane();
        BeginMatch(f,highSetting);
    }
    private void BeginMatch(FocusSystem f,bool high)
    {
        if(!InMatchProfile)return;
        if(!f.StartRoofDuel(high))
        {
            if(ScriptedMatch)throw new InvalidOperationException("RoofDuel unavailable");
            Main.NewText("请从项目里的练习场启动宿傩挑战。");
            return;
        }
        lastMatch=null;
        highSetting=high;
        fatigue=0;
        Log($"RoofDuel start high={high} boss={f.DuelEnemy?.boss} npc={f.DuelEnemy?.ModNPC?.Name} hp={f.DuelEnemy?.life} player={Main.LocalPlayer.statLife}");
    }
    private void TrackDuel(FocusSystem f)
    {
        string name=f.DuelStage;
        if(lastMatch==name && fatigue==f.DuelWounds+f.DuelBreaks+f.DuelDodges+f.DuelSnuffed)return;
        fatigue=f.DuelWounds+f.DuelBreaks+f.DuelDodges+f.DuelSnuffed;
        lastMatch=name;
        Log($"duel {name} age={f.DuelAge} clock={f.DuelTime} hp={Math.Max(0,f.DuelEnemy.life)} hero={Main.LocalPlayer.statLife} blocks={f.LiveBlocks} injuries={f.DuelWounds} dodges={f.DuelDodges} breaks={f.DuelBreaks} frozen={f.DuelFrozen} snuffed={f.DuelSnuffed}");
    }
}
