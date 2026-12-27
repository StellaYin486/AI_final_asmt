using System;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ModLoader;
using Terraria.DataStructures;
using Terraria.ID;
using FocusProbe;

namespace FocusBench;

// No seeded actor exists outside an explicit opt-in, isolated, camera-free run.
// Check the vanilla King Slime's real defence & HP before suppressing its loot.
public sealed class LabOnlyDrops : GlobalNPC
{
    public override bool PreKill(NPC n) => !TestSession.SkipLabDrop(n);
}

public sealed partial class TestSession
{
    private bool Stress => mode=="gesture-test" && Environment.GetEnvironmentVariable("FOCUS_STRESS")=="1";
    private NPC bystander,invulnerable,edge,late,king,eye;
    private int bossLife,untouched,bunnyLife,freezeFrames,watchHP,restored;
    private Vector2 eyePosition;
    private Projectile testRound;
    private bool confirmedTargets,confirmedEye;
    internal static bool SkipLabDrop(NPC n)
    {
        if (Main.dedServ || !IsTest)return false;
        var b=ModContent.GetInstance<TestSession>();
        return b.Stress && (ReferenceEquals(n,b.king)||ReferenceEquals(n,b.eye));
    }
    private static NPC SpawnProbe(Vector2 pos,int type,bool pinned)
    {
        var n=NPC.NewNPCDirect(new EntitySource_Misc("FocusBench"),pos,type);
        n.Center=pos;
        if (pinned)
        {
            n.aiStyle=-1;
            n.velocity=Vector2.Zero;
            n.noGravity=true;
            n.timeLeft=900;
            n.damage=0;
        }
        return n;
    }
    private void CombatStress(FocusSystem f)
    {
        if(!Stress || stage is not (4 or 5) || Main.netMode!=NetmodeID.SinglePlayer || !IsTest ||
            Main.worldName!=TestName)return;
        var player=Main.LocalPlayer;
        var root=player.MountedCenter-new Vector2(0,4);
        var d=f.PracticeAim;
        if(stage==5 && attempt==1 && testRound==null)
        {
            watchHP=player.statLife;
            testRound=MakeArrow(true);
            testRound.Center=root-new Vector2(165,0);
            testRound.velocity=new Vector2(17,0);
            testRound.damage=59;
        }
        if (attempt==1 && testRound!=null && !testRound.active && watchHP>0)
        {
            if(f.LiveBlocks!=1 || watchHP!=player.statLife)throw new InvalidOperationException("Infinity missed a crossing projectile");
            Log($"PASS infinity blocks={f.LiveBlocks} hp={watchHP}/{player.statLife}");
            watchHP=-1;
        }
        if (attempt==3 && f.PurpleTicks>=0)
        {
            var lateral=new Vector2(-d.Y,d.X);
            if(bystander==null)
            {
                bystander=SpawnProbe(root+d*104,NPCID.Bunny,true);
                bunnyLife=bystander.life;
                invulnerable=SpawnProbe(root+d*166,NPCID.Zombie,true);
                invulnerable.dontTakeDamage=true;
                untouched=invulnerable.life;
                edge=SpawnProbe(root+d*212+lateral*52,NPCID.BlueSlime,true);
                edge.life=edge.lifeMax=30000;
                edge.defense=0;
            }
            if (f.PurpleTicks>=20 && king==null)
            {
                // Preserve the actual King Slime's health, size, defence and AI.
                // Only its creation point is chosen, just ahead of the moving orb.
                king=SpawnProbe(root+d*473,NPCID.KingSlime,false);
                bossLife=king.life;
                Log($"King Slime summoned boss={king.boss} life={bossLife}/{king.lifeMax} def={king.defense} ai={king.aiStyle}");
            }
            if(f.PurpleTicks>=32 && late==null)
            {
                late=SpawnProbe(root+d*142,NPCID.BlueSlime,true);
                late.life=late.lifeMax=30000;
                late.defense=0;
            }
            if (f.PurpleTicks>=79 && !confirmedTargets)
            {
                string row=$"boss={bossLife}->{king.life} active={king.active} protected={untouched}->{invulnerable.life} critter={bunnyLife}->{bystander.life} edge={30000-edge.life} late={30000-late.life} core={f.HeartHits} rims={f.EdgeHits} tears={f.TearHits}";
                if (king.active || !king.boss || king.life>0 || bossLife<100 || !invulnerable.active || invulnerable.life!=untouched ||
                    !bystander.active || bystander.life!=bunnyLife || edge.life>=30000 || late.life>=30000 ||
                    f.HeartHits<2 || f.EdgeHits<1 || f.TearHits<1)throw new InvalidOperationException(row);
                Log("PASS target discrimination "+row);
                bystander.active=invulnerable.active=edge.active=late.active=false;
                confirmedTargets=true;

            }
        }
        if (attempt>=6 && f.VoidTicks>=0)
        {
            if (eye==null)
            {
                eye=SpawnProbe(root-new Vector2(187,141),NPCID.EyeofCthulhu,false);
                if(!eye.boss)throw new InvalidOperationException("Missing Eye");
            }
            if (f.VoidTicks is >=30 and <240)
            {
                if(freezeFrames++==0)eyePosition=eye.Center;
                if(!eye.active||!f.VoidHeld(eye)||Vector2.DistanceSquared(eyePosition,eye.Center)>.0001f)
                    throw new InvalidOperationException("Boss was not completely suspended.");
            }
            if (f.VoidTicks>=240 && !confirmedEye)
            {
                if(!f.VoidHeld(eye)&&Vector2.DistanceSquared(eyePosition,eye.Center)>1)restored++;
                if(restored>1)
                {
                    Log($"PASS boss freeze ticks={freezeFrames} drift=0 resumed={restored}");
                    eye.active=false;
                    confirmedEye=true;
                }
            }
        }
    }
    private void VerifyStress(FocusSystem f)
    {
        if (Stress && (!confirmedTargets || !confirmedEye || freezeFrames!=210 || watchHP!=-1 ||
            f.LiveBlocks<1 || !f.BattleActive))throw new Exception($"Incomplete stress check: discrimination={confirmedTargets} eye={confirmedEye} observed={freezeFrames}/210 guard={watchHP}");
    }
}
