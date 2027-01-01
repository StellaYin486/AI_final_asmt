using System;
using Terraria;
using Terraria.GameInput;
using Terraria.ModLoader;
using FocusProbe;
using Microsoft.Xna.Framework;

namespace FocusBench;

// Exercise real keybinds in the test client. Only positions of the training
// mouse and the sidestep are scripted. All casts go through the loopback link.
public sealed partial class TestSession
{
    private bool fireSeen, arrowHeld, vUsed, replayDuel, firedK, switched, measured;
    private int heroBefore, frozenSamples;
    private bool walkIn=true, checkingRecovery;
    private int approachTick,firstSpecial;
    private NPC previousBoss;
    private Projectile previousArrow;
    private Vector2 frozenAt, arrowAt;
    private Projectile heldArrow;
    private int frozenClock=-1, arrowLife;
    private string matchPhase;
    private void Tap(string id,string key)
    {
        var mode=PlayerInput.CurrentProfile.InputModes[InputMode.Keyboard];
        mode.Processkey(PlayerInput.Triggers.Current,key,InputMode.Keyboard);
        mode.Processkey(PlayerInput.Triggers.JustPressed,key,InputMode.Keyboard);
        if(!PlayerInput.Triggers.JustPressed.KeyStatus[id])throw new InvalidOperationException($"No {key} route to {id}.");
        Log($"duel routed {key}");
    }
    private void AimMatch()
    {
        var f=ModContent.GetInstance<FocusSystem>();
        Main.mouseLeft=false;
        if(replayDuel && !firedK)
        {
            firedK=true;
            Tap("FocusBench/Duel","K");
            return;
        }
        if(f.DuelEnded || !f.DuelActive || firedK)return;
        var p=Main.LocalPlayer;
        var cursor=f.DuelEnemy.Center-Main.screenPosition;
        Main.mouseX=(int)cursor.X;Main.mouseY=(int)cursor.Y;
        string state=f.DuelStage;int age=f.DuelAge;
        if(script=="1")
        {
            if(f.DuelTime>=62 && !vUsed)
            {
                Tap("FocusProbe/ChangeAttack","V");vUsed=true;
            }
            if(f.DuelTime>=201 && !switched)
            {
                Tap("FocusProbe/ChangeAttack","V");switched=true;
            }
            Main.mouseLeft=f.DuelTime>=94 && f.DuelTime<196 && f.InkShots<6;
            // Keep the centre in the telegraph until all tracking has stopped.
            if(state=="Furnace" && f.DuelLock>0 && p.Center.X-f.DuelMark<178)p.velocity.X=4.1f;
        }
        if(script=="5")
        {
            // Unlike the isolated contact fixture this run uses the native
            // right movement binding and combat pursuit. No actor is moved
            // by the test code in the uncut showcase.
            bool run=false;
            if(walkIn && f.DuelTime>45)
            {
                run=f.DuelEnemy.Center.X-p.Center.X>62;
                if(!run){walkIn=false;approachTick=f.DuelTime;}
            }
            if(!walkIn && !measured && f.DuelTime>approachTick+6)
            {
                measured=meleeDown=true;
                Log($"duel approach dx={f.DuelEnemy.Center.X-p.Center.X:F1} at {f.DuelTime}");
            }
            if(state=="Furnace" && f.DuelLock>0 && p.Center.X-f.DuelMark<167)run=true;
            if(run)
                PlayerInput.CurrentProfile.InputModes[InputMode.Keyboard].Processkey(PlayerInput.Triggers.Current,"D",InputMode.Keyboard);
            Main.mouseLeft=meleeDown;
        }
        if(script=="3")
        {
            if(state=="Arrival" && age>=54 && !measured)
            {
                p.Center=new Vector2(f.DuelEnemy.Center.X-46,p.Center.Y);
                measured=meleeDown=true;
            }
            Main.mouseLeft=meleeDown;
        }
    }

    private void MatchG()
    {
        pending=true;attempt++;
        Log($"duel start gesture {attempt}");
    }
    private void Shot(string name)
    {
        if(taken.Add(name))details.Add(Snapshot("duel-"+name));
    }
    private void MatchCheck(FocusSystem f,double elapsed)
    {
        if(checkingRecovery && !firedK)
        {
            if(f.DuelActive || f.PracticeStage!="Idle" || f.PracticeShots!=0 || previousBoss.active ||
               previousArrow.active || !f.LiveReady)
                throw new InvalidOperationException("Old effect reached new practice.");
            foreach(var q in Main.ActiveProjectiles)if(q.ModProjectile?.Mod.Name=="RoofDuel")throw new InvalidOperationException("Old blade leaked.");
            if(f.BattleClock>198)
            {
                checkingRecovery=false;
                Log("PASS cancel in flight");
                Log("PASS duel proof 6");
                replayDuel=true;
            }
            return;
        }
        if(elapsed>65 || Main.LocalPlayer.dead || !f.DuelActive && !replayDuel ||
            f.DuelActive && !f.DuelEnded && !f.DuelEnemy.boss)
            throw new InvalidOperationException($"Duel invalid stage={f.DuelStage} time={elapsed:F3} active={f.DuelActive}");
        if(firedK && !f.DuelEnded && f.DuelAge>=3)
        {
            if(f.DuelStage!="Arrival" || f.DuelHigh!=(script=="2") || f.DuelWounds!=0 ||
                f.DuelEnemy.life!=f.DuelEnemy.lifeMax || Main.LocalPlayer.statLife!=Main.LocalPlayer.statLifeMax2)
                throw new InvalidOperationException("K did not restore initial fight state.");
            var actor=f.DuelEnemy;
            CheckReset(f);
            if(f.DuelActive || actor.active)throw new InvalidOperationException("Reset left the boss alive.");
            foreach(var p in Main.ActiveProjectiles)
                if(p.ModProjectile?.Mod.Name=="RoofDuel")throw new InvalidOperationException("Stray roof attack.");
            Log("PASS duel retry and exit");
            f.ToggleLivePractice();
            foreach (var n in meleeTargets)n.active=false;
            Log("PASS duel");
            stage=10;
            WorldGen.SaveAndQuit(() => Main.QueueMainThreadAction(() => Main.instance.Exit()));
            return;
        }
        if(firedK || replayDuel){if(elapsed>53)throw new Exception("Retry input timeout");return;}
        var hero=Main.LocalPlayer;
        string s=f.DuelStage;int age=f.DuelAge;
        if(matchPhase!=f.PracticeStage)
        {
            matchPhase=f.PracticeStage;
            Log($"duel input {s} {age} {matchPhase}/{f.LiveSkill} casts={f.PracticeShots}");
        }
        if(s=="Arrival" && age>=31)Shot("entry");
        if(s=="Dismantle" && age>=55)Shot("fan");
        if(s=="Dismantle" && age>=79)Shot("guard");
        if(s=="Cleave" && age>=26)Shot("dash");
        if(s=="Cleave" && age>=38)Shot("close");
        if(s=="WorldCut" && age>=75 && f.VoidTicks<0)Shot("target");
        if(s=="WorldCut" && age>=107)Shot("rend");
        if(s=="Shrine" && age>=34)Shot("incantation");
        if(s=="Shrine" && age>=70)Shot("opening");
        if(s=="Barrage" && age>=68)Shot("curtain");
        if(s=="Furnace" && age>=87)Shot("draw");
        if(s=="Furnace" && f.DuelArrow!=null && age>=125)Shot("lance");
        if(s=="Furnace" && age>=149)Shot("blast");
        if(s=="Furnace")fireSeen=true;
        if(s=="Arrival" && heroBefore==0)heroBefore=hero.statLife;

        if(script=="1")
        {
            if(attempt==0 && s=="WorldCut" && age>=12)MatchG();
            if(attempt==1 && fireSeen && s=="Cleave" && age>=54)MatchG();
            if(attempt==2 && f.VoidTicks>=14 && f.LiveReady)MatchG();
        }
        if(script=="2")
        {
            if(attempt==0 && s=="Arrival" && age>=21)MatchG();
            if(attempt==1 && s=="Furnace" && age>=12)MatchG();
            if(arrowHeld && s=="WorldCut" && age is >=24 and <=38)hero.statLife=11;
        }
        if(script is "3" or "5")
        {
            if(f.MeleeStage=="Basic" && f.MeleeStep==4)meleeDown=false;
            if(f.MeleeStage=="Window" && f.MeleeFrame>=4 && meleeClicks<f.MeleeWindows && meleeClicks<4)
            { meleeDown=true;meleeClicks++; }
            else if(meleeClicks>0)meleeDown=false;
            if(meleeClicks==1 && f.MeleeFlashes==1)Shot("combo");
            if(meleeClicks==4 && f.MeleeStage=="Finale" && f.MeleeFrame>=25)Shot("combo-finale");
        }
        if(script=="6")
        {
            if(attempt==0 && s=="Furnace" && age>=24) MatchG();
            if(s=="Furnace" && f.DuelArrow!=null && age>=122)
            {
                if(f.PracticeStage!="Charging"||f.LiveSkill!="red")throw new InvalidOperationException("Not locked at reset");
                Log($"reset in flight: ready {f.PracticeStage} age={age}");
                previousBoss=f.DuelEnemy;previousArrow=f.DuelArrow;
                checkingRecovery=true;
                CheckReset(f);
                return;
            }
        }
        if(script=="5")
        {
            if(f.MeleeFlashes==4 && f.MeleeStage=="Idle" && attempt==0 && f.LiveReady)MatchG();
            if(f.RedHits>0)Shot("red-direct");
            if(f.PulseHits>0)Shot("funnel");
            if(s=="WorldCut" && age>108 && attempt==1 && f.LiveReady){firstSpecial++;MatchG();}
            if(fireSeen && s=="Cleave" && age>=47 && f.LiveReady && attempt==2)MatchG();
            if(attempt==3 && f.VoidTicks>=20 && f.LiveReady)MatchG();
            if(f.DuelTime>=990 && !fireSeen && attempt==0)
                throw new InvalidOperationException($"Approach or combo failed {f.MeleeHits} contacts and {f.MeleeFlashes} punches.");
        }
        if(script=="4")
        {
            if(s=="Furnace" && age==138)
            {
                if(f.DuelWounds!=2 || f.DuelBreaks!=0 || f.PracticeStage!="Controlling")
                    throw new InvalidOperationException("Blue control did not span a warned impact.");
                Log("PASS committed Blue survives direct fire");
            }
            if(attempt==0 && s=="Arrival" && age>=8) MatchG();
            if(f.RedHits>0) Shot("reversal");
            if(attempt==1 && s=="WorldCut" && age>=124 && f.LiveReady)MatchG();
            if(f.PulseHits>0) Shot("pull");
            if(f.BlueTicks>0 && f.BlueTicks%40==1)Log($"blue comparison d={Vector2.Distance(f.PracticeCenter,f.DuelEnemy.Center):0.0} strikes={f.PulseHits}");
            if(attempt==2 && f.LiveReady && f.PracticeShots==2 && f.DuelTime>941)MatchG();
            if(attempt==3 && f.VoidTicks>=44 && f.LiveReady)MatchG();
            if(attempt==4 && f.VoidTicks>=20 && f.LiveReady && f.PracticeShots==4)MatchG();
        }
        if(f.VoidTicks>=12 && !f.DuelEnded && f.VoidTicks<237)
        {
            if(frozenClock<0)
            {
                frozenAt=f.DuelEnemy.Center;frozenClock=f.DuelTime;
                if(f.DuelArrow!=null)
                {
                    heldArrow=f.DuelArrow;
                    arrowHeld=true;arrowAt=heldArrow.Center;arrowLife=heldArrow.timeLeft;
                    Log($"suspended fire arrow at {s} {age} life={arrowLife}");
                }
            }
            frozenSamples++;
            if(Vector2.Distance(f.DuelEnemy.Center,frozenAt)>.01f || f.DuelTime!=frozenClock ||
                !f.VoidHeld(f.DuelEnemy) || heldArrow!=null && (heldArrow.timeLeft!=arrowLife ||
                Vector2.Distance(heldArrow.Center,arrowAt)>.01f || !f.VoidHeld(heldArrow)))
                throw new InvalidOperationException("Void changed the duel clock or moved the frozen opponent / arrow.");
            if(f.VoidTicks>=42)Shot("freeze");
        }
        if(f.DuelEnded && age>=13)Shot("finish");
        if(f.DuelEnded && age>=70)Shot("result");
        if((f.DuelEnded && age>103) || (script=="3" && f.DuelTime>565))FinishMatch(f);
    }
    private void FinishMatch(FocusSystem f)
    {
        EndFilm();
        foreach(var save in details)save();
        string message=$"stage={f.DuelStage} peak={f.PeakStrike} hits={f.BattleHits} red={f.RedHits} blue={f.PulseHits} kills={f.BattleKills} ink={f.InkDirect} flashes={f.MeleeFlashes} blocks={f.LiveBlocks} frozen={frozenSamples} breaks={f.DuelBreaks} dodges={f.DuelDodges} arrow={arrowHeld} shattered={f.DuelSnuffed} wounds={f.DuelWounds} slow={f.ReducedFx} kicks={f.ScreenKicks} voices={f.CastWords} fxErrors={f.SoundFailures} shots={f.PracticeShots}";
        Log("duel stats "+message);
        if(f.LiveBlocks<2 || f.SoundFailures>0 || f.ReducedFx && f.ScreenKicks!=0 || !f.ReducedFx && f.ScreenKicks<2)
            throw new InvalidOperationException("Missing blocks or impacts: "+message);
        if(script=="1" && (f.DuelStage!="Victory" || f.DuelBreaks!=1 || f.InkDirect<2 || f.DuelDodges<1 ||
            f.PracticeShots!=2 || f.CastWords!=ExpectedLines(2) || f.HeartHits!=1 || f.PeakStrike!=999999 ||
            f.BattleKills!=1 || frozenSamples<90 || f.DuelWounds!=1))
            throw new InvalidOperationException("Duel 1 outcome mismatch: "+message);
        if(script=="2" && (f.DuelStage!="Defeat" || !f.DuelHigh || !arrowHeld || f.DuelSnuffed!=1 ||
            frozenSamples<172 || f.DuelWounds!=1 || f.PeakStrike!=999999 || Main.LocalPlayer.dead))
            throw new InvalidOperationException("Duel 2 outcome mismatch: "+message);
        if(script=="4" && (f.RedHits<1 || f.PulseHits<1 || f.DuelStage!="Victory" ||
            f.DuelWounds!=2 || f.DuelBreaks!=0 || f.CastWords!=ExpectedLines(5) || f.HeartHits!=1 || f.PracticeShots!=5 || frozenSamples<245 ||
            !taken.Contains("reversal") || !taken.Contains("pull")))
            throw new InvalidOperationException("Back-to-back casts or overlap mismatch: "+message);
        if(script=="5" && (f.MeleeFlashes!=4 || f.MeleeHits<8 || f.DuelStage!="Victory" || f.HeartHits!=1 ||
            f.PulseHits<1 || f.RedHits<1 || f.CastWords!=ExpectedLines(4) || f.DuelDodges!=1 || firstSpecial!=1 || frozenSamples<90))
            throw new InvalidOperationException("Showcase sequence mismatch: "+message);
        if(script=="3" && (f.MeleeFlashes!=4 || f.MeleeHits<8))throw new InvalidOperationException("Duel 3 combo missed: "+message);
        Log("PASS duel proof "+script);
        if(script=="3"){CheckReset(f);highSetting=false;}
        replayDuel=true;
    }
}
