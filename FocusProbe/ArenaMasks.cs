using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;
using Terraria.GameContent;

namespace FocusProbe;

// A porcelain face, lacquered black frame and a pair of loose cords. The same
// alpha silhouette is used for a hit flash and inside the controlled blue core.
// All coordinates are sampled at the actual NPC centre. No separate target hitbox.
public sealed partial class FocusSystem
{
    private Texture2D maskAtlas;
    private const int MaskSize=17;
    private static readonly Vector2 MaskOrigin=new(8.5f,9f);
    private static readonly string[] maskArt={
        ".................",
        ".#.............#.",
        ".#y#.........#y#.",
        ".#go###...###og#.",
        "..#oyww###wwyo#..",
        "..#swwoowwoows#..",
        ".#dwsswywywsswd#.",
        ".#ws##wwoww##sw#.",
        ".#woer##s##reow#.",
        "..#w##or#ro##w#..",
        ".#gswsss#ssswsg#.",
        ".#r#so#w#w#os#r#.",
        "..#.#g#w#w#g#.#..",
        ".....#dsosd#.....",
        "......#sgs#......",
        ".......###.......",
        "................."
    };
    private void WarmMasks()
    {
        if(maskAtlas!=null && !maskAtlas.IsDisposed)return;
        var px=new Color[MaskSize*MaskSize*4];
        for(int v=0;v<4;v++)
        for(int y=0;y<MaskSize;y++)
        for(int x=0;x<MaskSize;x++)
        {
            var a=maskArt[y][x];
            if(a=='.')continue;
            px[x+y*MaskSize+MaskSize*MaskSize*v] = v==3 ? Color.White : a switch
            {
                '#' =>new Color(13,8,31),
                'd' =>new Color(52,34,73),
                'w' =>v==0?new Color(255,240,204):v==1?new Color(199,239,255):new Color(255,206,149),
                's' =>v==0?new Color(190,146,146):v==1?new Color(112,146,211):new Color(208,112,77),
                'g' =>new Color(229,131,46), 'y'=>new Color(255,231,126),
                'o' =>v==1?new Color(69,47,142):new Color(142,27,51),
                'r'=>new Color(255,30,43), _=>new Color(255,218,105)
            };
        }
        maskAtlas=new Texture2D(Main.instance.GraphicsDevice,MaskSize,MaskSize*4);
        maskAtlas.SetData(px);
    }

    internal bool UseMask(NPC n)=>Rival(n) || NearRoof && IsLaneDummy(n);
    private void Mask(Vector2 at,NPC n,int id,bool captured,float flash)
    {
        bool held=VoidHeld(n);
        int tick=held?battleFrame-Math.Max(0,VoidTicks):battleFrame;
        float s=tick/60f+id*1.76f;
        var point=new Vector2(MathF.Round(at.X),MathF.Round(at.Y));
        if (!captured) point.Y+=MathF.Round(MathF.Sin(s*2.75f)*1.4f);
        float snap=Ease01(flash);
        var scale=new Vector2(2f+.16f*snap,2f-.14f*snap);
        Vector2 Origin=point-MaskOrigin*scale;
        var plain=new Rectangle(0,3*MaskSize,MaskSize,MaskSize);
        var art=new Rectangle(0,id*MaskSize,MaskSize,MaskSize);
        var batch=Main.spriteBatch;
        void Shape(Rectangle src,Vector2 p, Color c) =>
            batch.Draw(maskAtlas,p,src,c,0,Vector2.Zero,scale,SpriteEffects.None,0);
        if(captured)
        {
            foreach (var v in Cardinal)
                Shape(plain,Origin+v*1.5f,new Color(148,252,255));
            Shape(plain,Origin,new Color(9,20,68));
            Shape(art,Origin,new Color(74,144,176)*.87f);
            Shape(plain,Origin,new Color(217,249,255)*snap);
            return;
        }
        Color light=held?new Color(89,213,255,0):new Color(255,40,35,0);
        float pulse=.65f+.3f*MathF.Sin(s*3.6f);
        ForceVfx.Glare(point,29,23,light*.2f);
        for(int side=-1;side<=1;side+=2)
        {
            var start=point+new Vector2(13*side,5);
            float sway=MathF.Sin(s*3.7f+side);
            var mid=start+new Vector2(2*side+sway*2f,5);
            var end=mid+new Vector2(-2.5f*side+3*sway,6);
            Rod(start,mid,2.8f,new Color(31,12,40));
            Rod(mid,end,2.6f,new Color(31,12,40));
            Rod(start,mid,1.35f,new Color(239,60,65));
            Rod(mid,end,1.35f,new Color(182,24,56));
            Box(end.X-1,end.Y-1,2,2,new Color(255,209,118));
        }
        Shape(art,Origin,held ? new Color(109,173,239):Color.White);
        if (snap>0)Shape(plain,Origin,new Color(255,248,214)*(.93f*snap));
        for(int side=-1;side<=1;side+=2)
            ForceVfx.Glare(point+new Vector2(side*7,-1),7.5f,4f,light*pulse);
        if(id==2 && !lightFx)
        {
            // The high-health target has a split gold outer sight. Distinct
            // from the reticle that marks a successful black-flash pursuit.
            for(int i=0;i<4;i++)
            {
                float a=s*.51f+MathHelper.PiOver2*i;
                Vector2 start=point+new Vector2(MathF.Cos(a),MathF.Sin(a))*21;
                for(int j=1;j<=6;j++)
                {
                    float r=a+j*.102f;
                    Vector2 end=point+new Vector2(MathF.Cos(r),MathF.Sin(r))*21;
                    Rod(start,end,1f,new Color(255,167,84,0)*.63f);
                    start=end;
                }
            }
        }
    }
    private static readonly Vector2[] Cardinal={Vector2.UnitX,-Vector2.UnitX,Vector2.UnitY,-Vector2.UnitY};

    private void DrawMasks()
    {
        if(!NearRoof)return;
        for(int i=0;i<lane.Length;i++)
        {
            var n=lane[i];
            if(n==null || !n.active || n.life<=0 || !IsLaneDummy(n) || n!=Main.npc[n.whoAmI])continue;
            if(IsCaught(n) && Vector2.DistanceSquared(n.Center,PracticeCenter)<=100)continue;
            float flash=recent.TryGetValue(n,out var h)?Math.Clamp(1-(battleFrame-h.At)/7f,0,1):0;
            Mask(n.Center-Main.screenPosition,n,i%3,false,flash);
        }
    }

    private void DrawCaptured(NPC n,float flash)
    {
        var center=n.Center-Main.screenPosition;
        if(UseMask(n)) {Mask(center,n,Array.IndexOf(lane,n)%3,true,flash);return;}
        // Real hostiles keep their own shape inside the orb. Never substitute
        // a slime for a flying enemy, a modded sprite, or a humanoid.
        var image=TextureAssets.Npc[n.type];
        if (image==null || !image.IsLoaded) return;
        var texture=image.Value;
        var source=n.frame;
        if(source.Width<=0 || source.Height<=0 || source.Bottom>texture.Height || source.Right>texture.Width)return;
        var origin=new Vector2(source.Width/2f,source.Height/2f);
        var flip=n.spriteDirection==1?SpriteEffects.FlipHorizontally:SpriteEffects.None;
        void Sprite(Vector2 at,Color tint)=>Main.spriteBatch.Draw(texture,at,source,tint,n.rotation,origin,n.scale,flip,0);
        foreach(var d in Cardinal)Sprite(center+d*2,new Color(118,237,255));
        Sprite(center,Color.Lerp(new Color(35,77,147),Color.White,Ease01(flash)));
    }
}
