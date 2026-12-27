using System;
using System.Collections.Generic;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using ReLogic.Content;
using Terraria;
using Terraria.DataStructures;
using Terraria.GameContent;
using Terraria.ModLoader;

namespace FocusProbe;

// A real player layer: lighting, camera motion, normal world ordering and full
// rotations remain Terraria's. No inventory, equipment or collision-box edits.
public sealed class SorcererSuit : ModPlayer
{
    public override void HideDrawLayers(PlayerDrawSet drawInfo)
    {
        if (!SorcererLayer.ShouldDraw(drawInfo)) return;
        foreach (var layer in PlayerDrawLayerLoader.Layers)
            if (layer is not SorcererLayer) layer.Hide();
    }
}
public sealed class SorcererLayer : PlayerDrawLayer
{
    private static Texture2D[] layers;
    internal static Texture2D Portrait {get;private set;}
    public override Position GetDefaultPosition()=>PlayerDrawLayers.AfterLastVanillaLayer;
    internal static bool ShouldDraw(PlayerDrawSet info)
    {
        var p=info.drawPlayer;
        return !Main.dedServ && !Main.gameMenu && !info.headOnlyRender && p==Main.LocalPlayer && p.active &&
            !p.dead && !p.ghost && !p.mount.Active && p.gravDir>0 && !p.sitting.isSitting &&
            !p.sleeping.isSleeping && !p.invis && ModContent.GetInstance<FocusSystem>().BattleActive;
    }
    public override bool GetDefaultVisibility(PlayerDrawSet info)=>ShouldDraw(info);
    internal static void Warm()
    {
        if(layers!=null && !layers[0].IsDisposed)return;
        static Texture2D LoadTexture(string id)=>ModContent.Request<Texture2D>("FocusProbe/Assets/Actor/"+id,
            AssetRequestMode.ImmediateLoad).Value;
        layers=new[]{LoadTexture("back"),LoadTexture("legs"),LoadTexture("body"),LoadTexture("head"),
               LoadTexture("front"),LoadTexture("six-eyes")};
        Portrait=LoadTexture("Panel");
    }
    internal static void Release() {layers=null;Portrait=null;}
    protected override void Draw(ref PlayerDrawSet d)
    {
        if (d.shadow!=0 || !ShouldDraw(d)) return;
        Warm();
        var focus=ModContent.GetInstance<FocusSystem>();
        Vector2 feet=d.Position-Main.screenPosition+new Vector2(d.drawPlayer.width*.5f,d.drawPlayer.height+d.drawPlayer.gfxOffY);
        feet=new(MathF.Round(feet.X),MathF.Round(feet.Y));
        Pose pose=focus.PlayerPose(d.drawPlayer);
        var painter=new Painter(d.DrawDataCache,feet,pose,d.drawPlayer);
        painter.Paint();
    }

    internal struct Pose
    {
        internal int Index, Facing, Tick, Stage, HandType, DirLegs;
        internal bool Active, Gait, Air, Melee, Kick, Dynamic, Charge, Near, Raising;
        internal Vector2 Axis;
        internal float Blend, Eye, Swing, Lean, Breath, Run, Raise, Bob;
        internal MeleePhase Phase;
    }

    // All offsets use the player's foot line. Body art and arms are independent
    // so the release can aim vertically while the feet continue a run or jump.
    private readonly struct Painter
    {
        private const int W=36,H=28;
        private readonly List<DrawData> dst;
        private readonly Vector2 feet, top;
        private readonly Pose pose;
        private readonly int face;
        private readonly Color light;
        private static readonly Color Edge=new(16,15,38), Deep=new(28,27,57), Cloth=new(49,46,88),
            Mid=new(66,62,115), Rim=new(117,143,211), Skin=new(255,208,170), Palm=new(220,141,122);
        private static readonly Rectangle Pixel=new(0,0,1,1);
        internal Painter(List<DrawData> target,Vector2 anchor,Pose s,Player p)
        {
            dst=target; feet=anchor; pose=s; face=s.Facing;
            top=anchor+new Vector2(MathF.Round(s.Lean*face),MathF.Round(s.Bob+s.Breath));
            Color c=Lighting.GetColor(p.Center.ToTileCoordinates());
            light=Color.Lerp(c,Color.White,MathF.Max(.61f,s.Active?.88f:.62f));
        }
        private Vector2 At(float x,float y)=>top+new Vector2(x*face,y);
        private void Cell(int layer,int col,Vector2 origin,Color tint,float rot=0f)
        {
            dst.Add(new DrawData(layers[layer],origin,new Rectangle(W*col,face==1?0:H,W,H),tint,rot,
                new Vector2(18,26),2f,SpriteEffects.None,0));
        }
        private void Stroke(Vector2 a,Vector2 b,float width,Color color)
        {
            Vector2 v=b-a;
            dst.Add(new DrawData(TextureAssets.MagicPixel.Value,a,Pixel,color,v.ToRotation(),new Vector2(0,.5f),
                new Vector2(MathF.Max(1,v.Length())+1,width),SpriteEffects.None,0));
        }
        private void ClothJoint(Vector2 a,Vector2 b,Vector2 c,bool near,float size=8)
        {
            Color main=near?Cloth:Deep, highlight=near?Mid:Cloth;
            Stroke(a,b,size+1,Edge); Stroke(b,c,size,Edge);
            Stroke(a,b,size-2,main); Stroke(b,c,size-3,main);
            Stroke(a-Vector2.UnitY*2,Vector2.Lerp(a,b,.68f)-Vector2.UnitY*2,1.7f,highlight);
            Stroke(b-Vector2.UnitY*1.6f,Vector2.Lerp(b,c,.69f)-Vector2.UnitY*1.6f,1.35f,highlight);
        }
        private void Leg(float phase,bool near)
        {
            float k=MathF.Sin(phase),lift=MathF.Max(0,MathF.Cos(phase));
            float sign=near?-1:1, step=pose.DirLegs;
            Vector2 hip=At(2.3f*sign,-13);
            Vector2 knee=feet+new Vector2(face*(sign*2+step*k*4+lift*4),-8-5*lift);
            Vector2 heel=feet+new Vector2(face*(sign*2+step*k*8-lift*3),-2-5*lift);
            if (pose.Air)
            {
                knee=feet+new Vector2(face*(near?8:-1),near?-16:-8);
                heel=feet+new Vector2(face*(near?6:-7),near?-7:-3);
            }
            if (pose.Kick)
            {
                float liftK=pose.Raise,thrust=pose.Swing;
                knee=feet+new Vector2(face*(near?1+14*liftK:-3),-9-(near?17*liftK:0));
                heel=feet+new Vector2(face*(near?2+9*liftK+20*thrust:-5),-2-(near?12*liftK+13*thrust:0));
            }
            ClothJoint(hip,knee,heel,near,8);
            Vector2 toe=heel+new Vector2(face*4,0);
            if (near && pose.Kick && pose.Raise>.45f)
            {
                Stroke(heel+new Vector2(face,5),toe-new Vector2(0,5),8,Edge);
                Stroke(toe+new Vector2(0,4),toe-new Vector2(0,5),2,Rim);
            }
            else
            {
                Stroke(heel-new Vector2(face*3,0),toe+new Vector2(face*2,0),4,Edge);
                Stroke(heel-new Vector2(face,1),toe-new Vector2(0,1),2,near?Mid:Cloth);
            }
        }

        private void Arm(bool near)
        {
            bool main=pose.Near==near;
            Vector2 shoulder=At(near?-4:5,-22);
            Vector2 wrist=At(near?-9:10,-14), elbow=At(near?-11:9,-17);
            float blend=pose.Blend;
            if (main)
            {
                Vector2 dir=pose.Axis;
                // World target determines forearm and fingertip direction. A
                // bent elbow is projected into the free half-plane below it.
                Vector2 perp=new(-dir.Y*face,dir.X*face);
                float reach=pose.Melee?23f:21f;
                var target=At(1,-23)+dir*reach;
                if (pose.Raising)
                {
                    target=At(pose.Index==8?9:14,pose.Index==8?-27:-22);
                    dir=Vector2.UnitX*face;
                }
                if (pose.Melee && pose.Kick)target=At(8,-26);
                if (pose.Melee && pose.Stage==4)target=At(21,-24);
                var bend=Vector2.Lerp(shoulder,target,.5f)+perp*(pose.Melee?2:1.5f);
                wrist=Vector2.Lerp(wrist,target,blend);
                elbow=Vector2.Lerp(elbow,bend,blend);
                ClothJoint(shoulder,elbow,wrist,near);
                if (pose.HandType==0 || pose.Raising || pose.Melee && pose.Stage!=4)
                {
                    Stroke(wrist-dir*1.6f,wrist+dir*4,8,Edge);
                    Stroke(wrist,wrist+dir*2.8f,5.6f,Skin);
                    Stroke(wrist+new Vector2(0,1.8f),wrist+new Vector2(face*3,1.8f),1.8f,Palm);
                }
                else
                {
                    int col=pose.HandType==1 ? 2 : pose.HandType==2 ? 4 : 6;
                    // Each hand cut is from the corresponding true left/right source.
                    int y=col==2?12:col==4?14:10;
                    int h=col==2?5:col==4?5:7;
                    float angle=dir.ToRotation()-(face<0?MathF.PI:0f);
                    int x=face>0?27:W-34;
                    dst.Add(new DrawData(layers[4],wrist,new Rectangle(col*W+x,(face<0?H:0)+y,7,h),
                        light,angle,new Vector2(face>0?1:6,col==2?2.5f:col==4?2.5f:4.5f),2f,SpriteEffects.None,0));
                }
            }
            else
            {
                float open=pose.Raising ? 0 : blend;
                Vector2 outHand=pose.Melee && pose.Stage<4 && pose.Phase==MeleePhase.Basic ?
                    At(9,-27):At(-18,-12);
                elbow=Vector2.Lerp(elbow,At(-10,-19),open);
                wrist=Vector2.Lerp(wrist,outHand,open);
                ClothJoint(shoulder,elbow,wrist,near,7);
                Stroke(wrist-Vector2.UnitY*2,wrist+Vector2.UnitY*2,6,Edge);
                Stroke(wrist-Vector2.UnitY,wrist+Vector2.UnitY,4,Skin);
            }
        }

        internal void Paint()
        {
            int frame=pose.Index;
            if (pose.Dynamic)Arm(false); else Cell(0,frame,top,light);
            if (pose.Gait || pose.Air || pose.Kick)
            {
                Leg(pose.Run+MathF.PI,false);
                Leg(pose.Run,true);
            }
            else Cell(1,0,feet,light);
            Cell(2,frame,top,light);
            Cell(3,frame,top,light);
            if (pose.Dynamic)Arm(true); else Cell(4,frame,top,light);
            if (pose.Eye>.01f)
            {
                int col=frame==0?1:frame;
                Cell(5,col,top,Color.White*pose.Eye);
                Vector2 eye=At(frame is 2 or 4 or 6 ? 8:6,-31);
                Stroke(eye-new Vector2(face*7,0),eye+new Vector2(face*6,0),1f,
                    new Color(54,181,255,0)*(.58f*pose.Eye));
                Stroke(eye-new Vector2(0,1),eye+new Vector2(0,1),1f,new Color(173,253,255,0)*pose.Eye);
            }
        }
    }
}
public sealed partial class FocusSystem
{
    private float stride;
    private void TrackMotion()
    {
        if (!BattleActive) return;
        var p=Main.LocalPlayer;
        stride+=MathF.Abs(p.velocity.X)*.1625f;
        if (stride>MathF.Tau)stride%=MathF.Tau;
    }
    private static float Ease01(float p){p=Math.Clamp(p,0,1);return p*p*(3-2*p);}
    internal SorcererLayer.Pose PlayerPose(Player p)
    {
        PoseCount++;
        int face=p.direction;
        var pose=new SorcererLayer.Pose{
            Facing=face, Run=stride, Gait=MathF.Abs(p.velocity.X)>.1f, Air=MathF.Abs(p.velocity.Y)>.08f,
            Tick=battleFrame, Axis=Vector2.UnitX*face, DirLegs=1,
            Breath=MathF.Sin(battleFrame*.038f)*.58f
        };
        if (pose.Air || pose.Gait)
        {
            pose.Breath=0;
            pose.Bob=pose.Air ? -1 : -MathF.Abs(MathF.Sin(stride))*1.55f;
            MotionCount++;
        }
        bool charge=ChargingPractice;
        bool control=trial.Blue?.Active==true;
        int age=ReleaseAge;
        bool attack=MeleeMode && melee.Seq.Phase!=MeleePhase.Idle;
        if (attack && !trial.Busy)
        {
            var seq=melee.Seq; int f=seq.Frame;
            pose.Stage=seq.Step;
            pose.Phase=seq.Phase;
            if (seq.Phase==MeleePhase.Window || (f>=36 && seq.Phase is MeleePhase.Recovery or MeleePhase.Impact) ||
                 (seq.Phase==MeleePhase.Finale && f>85)) return pose;
            pose.Melee=pose.Dynamic=pose.Active=true;
            pose.Near=(seq.Step!=1 && seq.Step!=4)==(face>0);
            pose.Index=2;
            pose.Breath=pose.Bob=0;
            pose.Blend=1;
            float a=0;
            if(seq.Phase==MeleePhase.Basic && seq.Step<3)
            {
                pose.Blend=.2f+.8f*Ease01((f-3)/3f)*(1-Ease01((f-9f)/4f));
                pose.Lean=pose.Blend*2;
                a=-.1f;
            }
            else if(seq.Phase==MeleePhase.Basic && seq.Step==3)
            {
                pose.Kick=true;
                pose.Raise=Ease01(f/10f)*(1-Ease01((f-20f)/10));
                pose.Swing=Ease01((f-12f)/3f)*(1-Ease01((f-20f)/5f));
                pose.Blend=.85f;
            }
            else if(seq.Step==4)
            {
                pose.HandType=3;
                pose.Index=6;
                pose.Eye=.78f;
                pose.Blend=seq.Phase==MeleePhase.Basic ? Ease01(f/17f):1-Ease01((f-3)/32f);
            }
            else
            {
                pose.Eye=1;
                if (seq.Phase==MeleePhase.Chase)
                {
                    bool final=seq.Chain==3;
                    float release=Ease01((f-(final?26:seq.Chain==0?18:30))/(final?10f:4f));
                    a=final ? -1.76f+1.81f*release : -.91f+.48f*release;
                    pose.Blend=.48f+.52f*release;
                }
                if (seq.Phase==MeleePhase.Impact) {pose.Blend=1-Ease01((f-11)/25f);a=-.38f;}
                if (seq.Phase==MeleePhase.Finale)pose.Blend=1-Ease01((f-54)/32f);
            }
            pose.Axis=new Vector2(face*MathF.Cos(a),MathF.Sin(a));
            return pose;
        }
        if (!charge && !control && (InkPosing || age>=14 || trial.Busy))
        {
            if (!InkPosing)return pose;
            pose.Facing=InkAim.X<0?-1:1;
            pose.Near=pose.Facing>0;
            pose.Dynamic=true;
            pose.Index=2;pose.HandType=1;
            pose.Axis=InkAim; pose.Blend=1;
            return pose;
        }
        var skill=charge ? trial.Skill : releasedSkill;
        pose.Active=true;
        pose.Charge=charge;
        Vector2 aim=charge ? PracticeAim : releasedAim;
        if (skill==PracticeSkill.Blue && control && age>=8)
            aim=(Xna(trial.Blue.Center)-p.Center).SafeNormalize(aim);
        if (skill is PracticeSkill.Blue or PracticeSkill.Void && charge) aim.X=face;
        face=pose.Facing=MathF.Abs(aim.X)<.03f?face:aim.X<0?-1:1;
        pose.DirLegs=p.velocity.X*face<0?-1:1;
        pose.Near=(skill is PracticeSkill.Blue or PracticeSkill.Void)==(face>0);
        pose.Axis=aim;
        pose.Index=skill switch{PracticeSkill.Red=>1,PracticeSkill.Purple=>3,PracticeSkill.Blue=>5,_=>8};
        pose.Blend=charge ? Ease01(trial.Seconds(Now)/.085f):control ? 1 : 1-Ease01((age-6)/8f);
        pose.Eye=pose.Blend;
        if (charge)
        {
            if (pose.Blend<.96f)pose.Raising=pose.Dynamic=true;
            return pose;
        }
        if (skill==PracticeSkill.Void) {pose.Index=9;return pose;}
        if (control && age>=8) {pose.Index=7;return pose;}
        pose.Index++;
        pose.HandType=skill==PracticeSkill.Red?1:skill==PracticeSkill.Purple?2:3;
        pose.Lean=pose.Blend*(age<3?-1:1);
        pose.Dynamic=MathF.Abs(aim.Y)>.07f || pose.Blend<.99f;
        return pose;
    }
    private Vector2 CastAnchor()
    {
        var p=Main.LocalPlayer;
        float d=voidRange||blueRange || MathF.Abs(PracticeAim.X)<.03f ? p.direction:MathF.Sign(PracticeAim.X);
        var delta=trial.Skill switch {
            PracticeSkill.Red=>new Vector2(19*d,-39),
            PracticeSkill.Purple=>new Vector2(34*d,-35),
            PracticeSkill.Blue=>new Vector2(19*d,-24),
            _=>new Vector2(14*d,-35)
        };
        float t=Ease01(trial.Seconds(Now)/.085f);
        return p.Bottom+Vector2.Lerp(new Vector2(10*d,-14),delta,t);
    }
}
