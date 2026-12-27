using System;
using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ModLoader;
using Vec=System.Numerics.Vector2;

namespace FocusProbe;

public sealed partial class FocusSystem
{
    private readonly List<(Vector2 Normal,int Born,int Id)> blocks=new(24);
    private readonly Dictionary<NPC,(Vector2 Home, Vector2 Push,int Age)> pushes=new();
    private readonly List<NPC> activePushes=new();
    private int lastContact=-100;
    private Vector2 lastNormal;
    public int LiveBlocks {get;private set;}
    private void ClearInfinity()
    {
        blocks.Clear();
        pushes.Clear();
        activePushes.Clear();
        lastContact=-100;
        LiveBlocks=0;
    }
    private void ImpelDummy(NPC npc,Vector2 push)
    {
        if (pushes.ContainsKey(npc))
            pushes[npc]=(pushes[npc].Home,push,0);
        else
        {
            pushes[npc]=(npc.Center,push,0);
            activePushes.Add(npc);
        }
        npc.velocity=Vector2.Zero;
    }
    private void StepInfinityBodies()
    {
        for(int j=activePushes.Count-1;j>=0;j--)
        {
            var n=activePushes[j];
            bool stale=!IsLaneDummy(n)||!CanHurt(n);
            if (!stale && VoidHeld(n))continue;
            var (home,push,t)=pushes[n];
            if (!stale && !IsCaught(n) && (melee==null || !melee.Tracking(n)) && t<76)
            {
                // Inert range props have no native drag. Decelerate them and
                // let them glide back so repeated shots never lose a target.
                Vector2 move=t<21?push*MathF.Pow(.875f,t):
                    t<43?Vector2.Zero:(home-n.Center)/Math.Max(1,76-t);
                var d=Collision.TileCollision(n.position,move,n.width,n.height);
                if (!Collision.SolidCollision(n.position+d,n.width,n.height))n.position+=d;
                n.velocity=Vector2.Zero;
                pushes[n]=(home,push,t+1);
                continue;
            }
            pushes.Remove(n);
            activePushes.RemoveAt(j);
        }
        var player=Main.LocalPlayer;
        foreach(var n in Main.ActiveNPCs)
        {
            if (n.damage<=0 || !CanHurt(n) || HeavyBody(n) || VoidHeld(n) || IsCaught(n) ||
                (melee!=null && melee.Tracking(n))) continue;
            var normal=n.Center-player.Center;
            float r=29f+MathF.Min(28,MathF.Max(n.height,n.width)*.45f);
            if (normal.LengthSquared()>=r*r)continue;
            normal=normal.SafeNormalize(new Vector2(player.direction,0));
            var shift=player.Center+normal*r-n.Center;
            if (!n.noTileCollide)shift=Collision.TileCollision(n.position,shift,n.width,n.height);
            if (n.noTileCollide || !Collision.SolidCollision(n.position+shift,n.width,n.height))
                n.position+=shift;
            n.velocity-=normal*MathF.Min(0,Vector2.Dot(n.velocity,normal));
            lastNormal=normal;
            lastContact=battleFrame;
        }
        for (int j=blocks.Count-1;j>=0;--j)
            if(battleFrame-blocks[j].Born>=29)blocks.RemoveAt(j);
    }

    // A projectile crossing the shell between updates cannot tunnel through it.
    // Inside the approach band, skip steps without modifying its native velocity.
    private bool Intercept(Projectile p)
    {
        if (!p.active || !p.hostile || p.friendly || p.damage<=0) return false;
        Vector2 from=p.Center-Main.LocalPlayer.Center;
        float radius=38f+Math.Min(18,Math.Max(p.width,p.height)*.28f);
        Vector2 travel=p.velocity*(1+p.extraUpdates);
        if (from.LengthSquared() > MathF.Pow(radius+travel.Length()+58,2))return false;
        bool towards=Vector2.Dot(from,travel)<0;
        Vector2 end=from+travel;
        if (from.LengthSquared()<=radius*radius || towards &&
            GuardGeometry.TryBlock(new Vec(from.X,from.Y),new Vec(end.X,end.Y),radius,out _))
        {
            if (blocks.Count>=24)blocks.RemoveAt(0);
            blocks.Add((from.SafeNormalize(Vector2.UnitX),battleFrame,++LiveBlocks));
            p.active=false;
            audio.Cue("Glass",p.Center,.22f,.25f);
            return true;
        }
        if (towards)
        {
            float gap=from.Length()-radius;
            if (gap<18 && battleFrame%4!=0 || gap<44 && battleFrame%2!=0)return true;
        }
        return false;
    }

    private void DrawInfinity()
    {
        Vector2 p=Main.LocalPlayer.Center-Main.screenPosition;
        if (battleFrame-lastContact<5) GuardVisuals.Contact(p,lastNormal,35,battleFrame);
        foreach(var b in blocks) GuardVisuals.Block(p,b.Normal,38,battleFrame-b.Born,b.Id);
    }
}
