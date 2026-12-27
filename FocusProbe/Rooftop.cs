using System;
using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using ReLogic.Content;
using Terraria;
using Terraria.GameContent;
using Terraria.ModLoader;

namespace FocusProbe;

public sealed partial class FocusSystem
{
    private bool city;
    private Vector2 roof;
    private Texture2D skyline;
    private readonly Dictionary<NPC,(int Life,int At)> recent=new();
    public bool CityEnabled => city && BattleActive && lane!=null;
    private float RoofY=>roof.Y-Main.screenPosition.Y;
    private void SetStage(bool isolated)
    {
        recent.Clear();
        city=isolated && Environment.GetEnvironmentVariable("FOCUS_STAGE")!="forest";
        roof=Main.LocalPlayer.Bottom;
        if (isolated) WarmMasks();
        if (isolated) skyline=ModContent.Request<Texture2D>("FocusProbe/Assets/Scene/Twilight",
            AssetRequestMode.ImmediateLoad).Value;
    }

    internal bool OnLane(NPC n)=>BattleActive && IsLaneDummy(n);
    private void RegisterDamage(NPC n,int loss)
    {
        if (IsLaneDummy(n))recent[n]=(Math.Min(n.lifeMax,n.life+loss),battleFrame);
        if (recent.Count>20)
        {
            recent.Clear();
            recent[n]=(Math.Min(n.lifeMax,n.life+loss),battleFrame);
        }
    }

    private static void Box(float x,float y,float w,float h,Color c)
    {
        if(w<=0 || h<=0)return;
        Main.spriteBatch.Draw(TextureAssets.MagicPixel.Value,new Rectangle((int)MathF.Round(x),(int)MathF.Round(y),
            Math.Max(1,(int)MathF.Round(w)),Math.Max(1,(int)MathF.Round(h))),new Rectangle(0,0,1,1),c);
    }
    private static void Rod(Vector2 start,Vector2 end,float width,Color tint)
    {
        var v=end-start;
        Main.spriteBatch.Draw(TextureAssets.MagicPixel.Value,start,new Rectangle(0,0,1,1),tint,
            v.ToRotation(),new Vector2(0,.5f),new Vector2(v.Length()+1,width),SpriteEffects.None,0);
    }

    private void DrawTargetGauges()
    {
        if (lane==null || ChargingPractice && voidRange)return;
        foreach(var n in lane)
        {
            if (!OnLane(n) || !n.active || n.life<=0 || n.life==n.lifeMax ||
                !recent.TryGetValue(n,out var hit))continue;
            int age=battleFrame-hit.At;
            if (age>=170 || (IsCaught(n) && Gap2(n,PracticeCenter)<21*21))continue;
            float opacity=1-Ease01((age-136)/34f);
            const int w=34;
            var p=n.Top-Main.screenPosition-new Vector2(w*.5f,17);
            float ratio=n.life/(float)n.lifeMax;
            float last=MathHelper.Lerp(hit.Life/(float)n.lifeMax,ratio,Ease01((age-4)/19f));
            Box(p.X-1,p.Y-1,w+2,5,new Color(8,9,26)*(.87f*opacity));
            Box(p.X,p.Y,w*last,3,new Color(246,207,160)*opacity);
            Box(p.X,p.Y,w*ratio,3,new Color(238,68,93)*opacity);
            Box(p.X,p.Y,w*ratio,1,new Color(255,153,120)*opacity);
        }
    }

    private bool NearRoof
    {
        get
        {
            var d=Main.LocalPlayer.Bottom-roof;
            return CityEnabled && d.X>=-668 && d.X<=1350 && d.Y<28 && d.Y>-430;
        }
    }

    public override void PostDrawTiles()
    {
        if (!BattleActive || Main.mapFullscreen || (trial.LatestDomain==null && !ChargingPractice &&
            trial.Effects.Count==0 && beats.Count==0 && !NearRoof && !DuelActive))return;
        var b=Main.spriteBatch;
        b.Begin(SpriteSortMode.Deferred,BlendState.AlphaBlend,SamplerState.PointClamp,DepthStencilState.None,
            RasterizerState.CullNone,null,Main.GameViewMatrix.TransformationMatrix);
        try
        {
            if (NearRoof)Rooftop();
            duel?.EnvironmentLayer();
            if (trial.LatestDomain is DomainField field)
            {
                // Keep the old sky behind a second expanding ring. The
                // gameplay radius and all freeze timers stay independent.
                bool relay=false;
                if(field.Ticks<DomainField.ExpansionTicks+7)
                {
                    for (int i=trial.Effects.Count-1;i>=0;i--)
                    {
                        var old=trial.Effects[i].Domain;
                        if (old==null || old==field || !old.Freezing || old.Ticks<DomainField.ExpansionTicks)continue;
                        relay=true;
                        if(field.Ticks<DomainField.ExpansionTicks)
                            DomainVisuals.Field(Xna(old.Center)-Main.screenPosition,old.Radius,old.Seconds,DuelActive);
                        break;
                    }
                }
                DomainVisuals.Field(Xna(field.Center)-Main.screenPosition,field.Radius,field.Seconds,DuelActive,relay);
            }
            DrawBattleBackdrop();
            DrawMasks();
            duel?.Playfield();
            // Backlight and the heavy streams pass behind the sprite. The
            // fingertips and the near edge are painted again in front.
            if (ChargingPractice && !voidRange && Active)
            {
                Vector2 p=CastAnchor()-Main.screenPosition;
                float sec=trial.Seconds(Now);
                if (blueRange)BlueVisuals.Charge(p,sec);
                else if (purpleRange)PurpleVisuals.Charge(p,PracticeAim,sec,trial.Glow(Now));
                else RedVisuals.Charge(p,sec,trial.Glow(Now));
            }
        }
        finally {b.End();}
    }

    private void Rooftop()
    {
        float w=Main.screenWidth,h=Main.screenHeight;
        Vector2 center=new(w*.5f,h*.5f);
        var bounds=center/Main.GameViewMatrix.Zoom;
        float left=center.X-bounds.X-3,right=center.X+bounds.X+3;
        float floor=MathF.Floor(RoofY);
        Vector2 anchor=roof-Main.screenPosition;
        var move=anchor-center;
        float t=battleFrame/60f, span=2*bounds.X;
        float scale=Math.Max((span+110)/skyline.Width,(2*bounds.Y+70)/skyline.Height);
        var topLeft=center-new Vector2(skyline.Width,skyline.Height)*(.5f*scale)+
            new Vector2(Math.Clamp(move.X*.052f,-48,48),Math.Clamp(move.Y*.061f,-28,28));
        Main.spriteBatch.Draw(skyline,topLeft,null,Color.White,0,Vector2.Zero,scale,SpriteEffects.None,0);
        // Distant warning lamps blink independently. Light drifts with the
        // buildings, the walkway is locked to the physical blocks underneath.
        for(int i=0;i<3;i++)
        {
            float q=.46f+.39f*MathF.Cos(t*3.8f+i*4f);
            Vector2 pos=topLeft+scale*(i==0?new Vector2(284,483):i==1?new Vector2(1492,321):new Vector2(1452,380));
            ForceVfx.Glare(pos,10,9,new Color(255,37,32,0)*q);
            Box(pos.X,pos.Y,1.5f,1.8f,new Color(255,128,95,0)*q);
        }
        if (!lightFx)
        for (int i=0;i<69;i++)
        {
            float drift=(i%4+1)*.002f*t;
            float px=(i*.618034f+drift)%1,py=(i*.38194f+.23f*MathF.Sin(i*77f)+1)%1;
            float q=.5f+.43f*MathF.Sin(i*4.8f+t*(i%3+1)*.73f);
            Vector2 v=new(left+px*span,center.Y+bounds.Y*(py*1.03f-.93f)+6*MathF.Sin(t+i));
            if (i%8==0)ForceVfx.Glare(v,5,4,new Color(108,179,255,0)*q);
            Box(v.X,v.Y,1+(i%10==0?1:0),1,new Color(137,195,255,0)*q);
        }
        float edgeA=anchor.X-680,edgeB=anchor.X+1352;
        Color dark=new(7,12,31),panel=new(22,30,65), lit=new(66,99,159),gloss=new(103,148,203);
        float far=MathF.Min(edgeB,right)-MathF.Max(edgeA,left);
        if(far<0)return;
        // The rail cross beams, lamps, brackets, insulators and each steel
        // cable are world-space geometry with their own parallax anchors.
        for(int i=-4;i<8;i++)
        {
            float x=anchor.X+i*176f+18;
            if (x+185<left || x>right || x<edgeA-40)continue;
            Box(x-3,floor+15,11,45,dark);
            Box(x-1,floor+19,2,34,panel);
            Rod(new Vector2(x,floor+54),new Vector2(x+41,floor+15),5,dark);
            Rod(new Vector2(x+175,floor+54),new Vector2(x+128,floor+15),5,dark);
            if (i%3==1 || i==-2)
            {
                Box(x-10,floor+43,26,h,new Color(6,12,28));
                Box(x-6,floor+46,4,h,new Color(18,27,53));
                Box(x-13,floor+60,32,3,panel);
                Box(x-15,floor+56,36,4,dark);
            }
            Vector2 prev=new(x,floor+26);
            for (int j=1;j<=14;j++)
            {
                float u=j/14f;
                var next=new Vector2(x+176*u,floor+26+4*(17+6*MathF.Cos(i*79))*u*(1-u));
                Rod(prev,next,2,dark);
                if (i%2==0)Rod(prev+new Vector2(0,5),next+new Vector2(0,5),1,dark);
                prev=next;
            }
            Box(x-11,floor+21,24,7,panel);
            Box(x-7,floor+22,15,3,new Color(100,164,192));
            Box(x-7,floor+23,13,1,new Color(196,245,255));
            ForceVfx.Glare(new Vector2(x,floor+23),31,11,new Color(36,129,209,0)*.6f);
        }
        Box(edgeA,floor,edgeB-edgeA,16,dark);
        Box(edgeA,floor,edgeB-edgeA,2,gloss);
        Box(edgeA,floor+2,edgeB-edgeA,2,lit);
        Box(edgeA,floor+4,edgeB-edgeA,6,panel);
        Box(edgeA,floor+14,edgeB-edgeA,1,lit*.73f);
        for(float x=edgeA;x<edgeB;x+=48)
        {
            if(x<left-48||x>right)continue;
            Box(x,floor,2,11,dark); Box(x+6,floor+5,2,2,lit); Box(x+39,floor+5,2,2,lit);
            Box(x+8,floor+1,26,1,new Color(130,178,219));
            Box(x+12,floor+7,22,2,new Color(13,20,47));
        }
        // Two off-axis lamps frame the opening view; no bright fixture crosses
        // the hand signs at spawn. They are decorative and have no collision.
        for(int i=-1;i<=2;i++)
        {
            float x=anchor.X-404+802*i;
            if(x<left-80||x>right+80 || x<edgeA||x>edgeB)continue;
            int side=i%2==0?1:-1;
            Box(x-3,floor-96,6,96,dark);Box(x-2,floor-93,1,89,lit);
            Box(x-6,floor-18,12,18,panel);Box(x-5,floor-16,10,13,dark);
            Box(x-4,floor-81,8,3,lit);
            Box(x-(side<0?30:0),floor-100,30,5,dark);
            Rod(new Vector2(x,floor-84),new Vector2(x+side*19,floor-97),3,dark);
            Box(x+side*24-10,floor-96,21,3,new Color(246,206,155));
            ForceVfx.Glare(new Vector2(x+side*24,floor-94),49,21,new Color(245,140,102,0)*.51f);
            ForceVfx.Glare(new Vector2(x+side*24,floor-44),33,72,new Color(153,91,54,0)*.36f);
        }
        // Reflected light only. No tiles are changed by any technique.
        if(ChargingPractice)
        {
            Color reflection=voidRange?new Color(127,212,255,0):blueRange?new Color(24,144,245,0):
                purpleRange?new Color(169,52,255,0):new Color(241,26,63,0);
            ForceVfx.Glare(new Vector2(CastAnchor().X-Main.screenPosition.X,floor+1),77,8,reflection*.79f);
        }
    }
}

// Only the arena targets adopted by this session are affected. No drops or
// event flags from disposable dummies. All ordinary NPCs retain their rules.
public sealed class ArenaTarget : GlobalNPC
{
    private static bool InLane(NPC n)=>!Main.dedServ && ModContent.GetInstance<FocusSystem>().OnLane(n);
    public override bool PreKill(NPC n)=>!InLane(n);
    public override void ModifyIncomingHit(NPC n,ref NPC.HitModifiers modifiers)
    {
        if(!Main.dedServ)ModContent.GetInstance<FocusSystem>().MeasureDummyHit(n,ref modifiers);
    }
    public override bool PreDraw(NPC n,SpriteBatch batch,Vector2 screenPos,Color color)=>
        Main.dedServ || !ModContent.GetInstance<FocusSystem>().UseMask(n);
    public override void EditSpawnRate(Player player,ref int spawnRate,ref int maxSpawns)
    {
        if(!Main.dedServ && ModContent.GetInstance<FocusSystem>().CityEnabled)maxSpawns=0;
    }
    public override bool? DrawHealthBar(NPC n,byte hbPosition,ref float scale,ref Vector2 position)=>
        InLane(n)?false:null;
    public override void DrawEffects(NPC n,ref Color color)
    {
        if (InLane(n))color=Color.Lerp(color,Color.White,.67f);
    }
}
