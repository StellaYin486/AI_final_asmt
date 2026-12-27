using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;

namespace FocusProbe;

// One GPU atlas, six analytical masks. RGB with A=0 is additive in the
// premultiplied world batch. None of the FX consume Terraria's game RNG.
internal static class ForceVfx
{
    private static Texture2D sheet;
    private const int S=192;
    private static readonly Vector2 Mid=new(S*.5f);
    private static readonly Color White=new(248,249,255,0), Pink=new(255,41,86,0),
       Lava=new(255,87,40,0), Sky=new(38,156,255,0), Aqua=new(134,242,255,0),
       Lilac=new(239,147,255,0), Iris=new(135,35,255,0), Night=new(11,4,35), Crimson=new(58,1,18);
    private static float Sat(float a)=>Math.Clamp(a,0f,1f);
    private static float E(float a){a=Sat(a);return a*a*(3-2*a);}
    private static float Piece(float n)=>n-MathF.Floor(n);
    private static Vector2 N(Vector2 d)=>new(-d.Y,d.X);
    private static Vector2 R(float a)=>new(MathF.Cos(a),MathF.Sin(a));
    private static float Rand(int seed)
    {
        uint a=(uint)seed*747796405u+2891336453u;
        a=((a>>((int)(a>>28)+4))^a)*277803737u;
        return ((a>>22)^a)/4294967296f;
    }
    internal static void Warm()
    {
        if(sheet!=null && !sheet.IsDisposed)return;
        var data=new Color[S*S*6];
        for(int y=0;y<S;y++)for(int x=0;x<S;x++)
        {
            float u=(x+.5f)/S*2-1,v=(y+.5f)/S*2-1;
            float r=MathF.Sqrt(u*u+v*v), a=MathF.Atan2(v,u), q=(u+1)*.5f, h=MathF.Abs(v);
            float f=E(8*(1-r)), rms=Rand(x*481+y*3214);
            float cloud=(MathF.Sin(a*6+7*r)+MathF.Sin(a*19+3*r)*.5f+MathF.Cos(a*37-r*9)*.32f);
            float rad=r-.033f*cloud;
            void Put(int id,float alpha) => data[x+(id%3)*S+(y+id/3*S)*S*3]=Color.White*Sat(alpha);
            Put(0,MathF.Exp(-r*r*4.78f)*f);
            Put(1,E((MathF.Min(q*1.25f,(1-q)*5.2f)-h)*15)*E(q*3.3f));
            Put(2,f*(E((rad-.703f)*12)*(1-E((rad-.842f)*27))*(.62f+.25f*cloud+.22f*rms)
                        + E((.013f-MathF.Abs(rad-.87f))*135)));
            Put(3,E((r-.49f)*1.4f)*(.94f+rms*.06f));
            Put(4,E((.024f-MathF.Abs(.826f-r))*90f)+.4f*E((.065f-MathF.Abs(.826f-r))*18f));
            Put(5,E((.98f-r)*10)*E((r-.26f)*5)*E((MathF.Sin(a*4+r*10+cloud*.55f)-.22f)*1.8f)
                *(.6f+.4f*rms));
        }
        sheet=new(Main.instance.GraphicsDevice,3*S,2*S);
        sheet.SetData(data);
    }
    internal static void Unload(){sheet?.Dispose();sheet=null;}
    internal static void Tex(int type,Vector2 p,float rx,float ry,Color tint,float angle=0f)
    {
        if (rx<=.005f||ry<=.005f)return;
        Main.spriteBatch.Draw(sheet,p,new Rectangle(type%3*S,type/3*S,S,S),tint,angle,Mid,new Vector2(rx,ry)*(2f/S),SpriteEffects.None,0);
    }
    private static void Line(Vector2 a,Vector2 b,float w,Color c)
    {
        Vector2 v=b-a;
        Main.spriteBatch.Draw(sheet,a,new Rectangle(S/2,S/2,1,1),c,
            v.ToRotation(),new Vector2(0,.5f),new Vector2(v.Length()+.5f,w),SpriteEffects.None,0);
    }
    internal static void Needle(Vector2 a,Vector2 b,float w,Color c)
    {
        Vector2 d=b-a;
        Tex(1,(a+b)*.5f,d.Length()*.5f,w,c,d.ToRotation());
    }
    internal static void Arc(Vector2 a,Vector2 b,float spread,float width,int seed,Color dark,Color bright,
                            float fade,bool fork=true)
    {
        Vector2 d=b-a, normal=N(d.SafeNormalize(Vector2.UnitX));
        Vector2 prev=a;
        for(int i=1;i<=9;i++)
        {
            float u=i/9f;
            float jump=spread*(Rand(seed+i*31)-.5f)*MathF.Sin(u*MathF.PI);
            Vector2 tip=a+d*u+normal*jump;
            float r=width*(1.01f-.7f*u);
            Line(prev,tip,r*3.4f,dark*fade);
            Line(prev,tip,r*1.65f,bright*fade);
            if(r>.9f)Line(prev,tip,r*.65f,White*(.89f*fade));
            if (fork && (i==3||i==6))
            {
                Vector2 branch=prev+d*.18f+normal*spread*(Rand(seed+i)>.5f?.46f:-.46f);
                Vector2 end=branch+d*.14f+normal*spread*(Rand(seed+i*29)-.5f);
                Line(prev,branch,r*1.26f,bright*fade);
                Needle(end,branch,r,bright*fade);
            }
            prev=tip;
        }
    }
    internal static void Vignette(Color c,float strength)
    {
        Vector2 screen=new(Main.screenWidth,Main.screenHeight), half=screen*.5f;
        Vector2 dim=half/Main.GameViewMatrix.Zoom;
        Tex(3,half,dim.X+2,dim.Y+2,c*strength);
    }
    internal static void Glare(Vector2 center,float rx,float ry,Color c,float angle=0f)=>Tex(0,center,rx,ry,c,angle);
    internal static void Charging(Vector2 p,PracticeSkill skill,float sec,float power,bool full)
    {
        float q=E(sec/.17f), strength=q*(.6f+.4f*power);
        bool red=skill==PracticeSkill.Red, purple=skill==PracticeSkill.Purple, domain=skill==PracticeSkill.Void;
        Color tint=red?Pink:purple?Iris:Sky;
        Color dark=red?Crimson:purple?Night:new Color(2,15,46);
        if (full) Vignette(dark,strength*(domain?.85f:.38f));
        if (domain || strength<.01f)return;
        float turn=sec*(red?-2.9f:2.1f);
        Tex(0,p,red?175:139,red?130:99,dark*(.36f*strength));
        Tex(5,p,red?92:64,red?70:43,tint*(.42f*strength),turn);
        if (!full)return;
        for(int i=0;i<(red?37:20);i++)
        {
            float u=Piece(sec*(.82f+Rand(i)*.9f)+Rand(i+65));
            float r=13+(1-u)*(1-u)*(red?98:75);
            Vector2 dir=R(turn*.7f+2.4f*i+u*1.74f);
            dir.Y*=dir.Y>0?.46f:.91f;
            Vector2 at=p+dir*r;
            Needle(at+dir*(9+r*.24f)-N(dir)*(r*.33f),at,1f+Rand(i+92)*1.3f,
                   (i%4==0?White:tint)*(strength*MathF.Sin(u*MathF.PI)));
        }
        if (purple && power<1)
        {
            float v=E((power-.32f)/.46f)*(1-E((power-.81f)/.19f));
            for(int j=0;j<2;j++)
            {
                float side=j==0?1:-1;
                Vector2 d=R(sec*4.1f+1.21f)*side;
                Arc(p+d*54,p,36,1.7f,(int)(sec*18)+j*37,Night,j==0?Sky:Pink,v);
            }
        }
    }

    internal static void Orbit(Vector2 p,float seconds,float axis,bool full)
    {
        float t=seconds;
        float q=E(t/.24f);
        if (q<=.01f)return;
        Tex(0,p,136,131,new Color(3,15,65)*(.46f*q));
        Tex(5,p,108,99,new Color(23,119,246,0)*(.56f*q),t*2.1f);
        for(int i=0;i<(full ? 52:18);i++)
        {
            float u=Piece(t*(.74f+.53f*Rand(i*61))+Rand(i*17+440));
            float reach=33+99*(1-u*u);
            float th=i*2.4f+u*1.86f+t*.58f;
            Vector2 d=R(th);
            var at=p+d*reach-new Vector2(axis*(1-u)*33,0);
            var after=p+R(th+.11f)*(reach-9-u*14);
            Color c=i%4==0?Aqua:i%3==0?new Color(4,36,91):Sky;
            Needle(at,after,1.1f+Rand(i+331)*2.14f,c*(q*MathF.Sin(u*MathF.PI)));
        }
        if (!full)return;
        for(int j=0;j<3;j++)
        {
            float phase=Piece(t*.68f+j/3f);
            float size=127-80*phase;
            Tex(4,p,size*1.21f,size*.41f,Sky*(.59f*q*MathF.Sin(phase*MathF.PI)),t*1.54f+j*.9f);
        }
    }

    internal static void Passage(PurpleFlight ball,bool full)
    {
        Vector2 d=new(ball.Direction.X,ball.Direction.Y), n=N(d);
        Vector2 p=new Vector2(ball.Center.X,ball.Center.Y)-Main.screenPosition;
        float r=ball.Radius, t=ball.Age;
        float fade=1-E((ball.Ticks-PurpleFlight.FlightTicks)/10f);
        if (fade<=0)return;
        float a=d.ToRotation(), spin=t*3.8f;
        Tex(0,p,r*3.4f,r*2.9f,Night*(.84f*fade));
        Tex(5,p,r*2.23f,r*2.07f,Iris*(.72f*fade),spin);
        for(int i=0;i<4;i++)
        {
            float u=Piece(t*2.9f+i*.25f);
            float along=r*(.45f-u*2.5f);
            if (-along>ball.Distance+34)continue;
            float heat=MathF.Sin(u*MathF.PI)*fade;
            Tex(i==0?2:4,p+d*along,r*(.34f+.35f*u),r*(1+u*.95f),
                (i%2==0?Lilac:Iris)*(.64f*heat),a);
        }
        if (!ball.Full || !full)return;
        // Coherent branches run along the wound rather than strobing randomly.
        int phase=ball.Ticks/4;
        for(int i=0;i<7;i++)
        {
            int seed=phase+i*474;
            float side=i%2==0?1:-1;
            float reach=MathF.Min(ball.Distance+r*.12f,r*(1.46f+Rand(seed)*3.8f));
            Vector2 begin=p+n*(side*r*(.58f+.4f*Rand(i)));
            Vector2 end=p-d*reach+n*side*r*(1.14f*Rand(seed+3));
            Arc(begin,end,MathF.Min(68f,reach*.49f),1.63f,seed,new Color(35,1,76),i%2==0?Lilac:Sky,.85f*fade);
        }
        for(int i=0;i<37;i++)
        {
            float u=Piece(t*1.77f+Rand(i*327));
            float along=MathF.Min(ball.Distance+r,r*5)*u;
            float side=r*(1.05f+Rand(i+13)*1.16f)*(i%2==0?1:-1);
            Vector2 start=p-d*along+n*side;
            Needle(start-d*(12+60*Rand(i)),start,1.95f, (i%4==0?Night:i%2==0?Lilac:Iris)*((1-u)*fade));
        }
    }

    internal static void Pressure(Beat kind,Vector2 p,Vector2 aim,int age,int seed,float strength)
    {
        // Short high-contrast impact planes, not a white screen. A spray of
        // tapered speed lines pulls inward before the near ring breaks outward.
        float life=age/20f;
        float snap=1-E((life-.035f)/.7f);
        if(snap<.002f)return;
        bool core=kind==Beat.CoreHit,red=kind==Beat.RedHit,finish=kind==Beat.Black && strength>1.1f;
        float size=core?335:finish?268:red?Math.Clamp(strength*1.6f,122,232):137;
        Color light=core?Lilac:red?Lava:Pink;
        Color dark=core?Night:new Color(27,1,21);
        Tex(0,p,size*1.94f,size*1.41f,dark*(.79f*snap));
        var side=N(aim);
        for (int i=0;i<(core?46:24);i++)
        {
            int rnd=seed+i*87;
            Vector2 v=R((i*.6180339f+Rand(rnd)*.04f)*MathF.Tau);
            float near=size*(.28f+Rand(rnd+2)*.4f+.84f*life);
            float far=near+size*(.13f+Rand(rnd+7)*.56f);
            Vector2 q=p+v*near,w=p+v*far;
            float wide=1.1f+4.7f*Rand(rnd+4);
            Needle(q+side*2,w+side*2,wide*1.47f,dark*(snap*.83f));
            Needle(q,w,wide*.74f,light*(snap*.52f));
            if (i%4==0) Needle(q,w,wide*.19f,White*(snap*.78f));
        }
        if (core || finish)
        {
            // An oblique cut stays on the strike axis as the camera recoils.
            float length=size*(.5f+E(life*3f));
            Tex(0,p,length*2.4f,34*snap,light*(snap*.45f),aim.ToRotation());
            for(int i=-1;i<=1;i+=2)
            {
                var at=p+side*(i*(2+life*14f));
                Needle(at-aim*(length*.52f),at+aim*length,3.6f*snap,
                    (i>0?light:White)*(.84f*snap));
            }
        }
    }

    internal static void Heart(PurpleFlight b)
    {
        if (!b.Full || b.Ticks>=PurpleFlight.FlightTicks+8)return;
        Vector2 p=new Vector2(b.Center.X,b.Center.Y)-Main.screenPosition;
        float r=b.Radius*StrikeRules.CoreFraction;
        float q=(1-E((b.Ticks-PurpleFlight.FlightTicks)/8f))*(.8f+.2f*E(b.Age/.12f));
        Tex(4,p,1.21f*r,1.21f*r,White*(q*.86f));
        Tex(0,p,5.6f*r,2.2f,White*(q*.81f));
        Tex(0,p,2.8f,r*2.36f,Lilac*q,.26f);
    }

    internal static void Response(Beat kind,Vector2 p,Vector2 dir,float size,int ticks,int seed,bool full)
    {
        bool red=kind is Beat.RedHit or Beat.RedCast;
        bool core=kind==Beat.CoreHit;
        bool violet=core || kind is Beat.VioletCast or Beat.Graze;
        bool blue=kind is Beat.Pull or Beat.Crush or Beat.Death;
        bool black=kind==Beat.Black;
        bool launch=kind is Beat.VioletCast or Beat.RedCast;
        bool small=kind is Beat.Ink or Beat.Graze or Beat.Crush or Beat.Fist;
        float life=small?12f:launch?16f:kind==Beat.Death?28f:24f;
        float t=ticks/life;
        if (t>=1)return;
        float pwr=1-t, alpha=1-E((t-.25f)/.75f);
        float outwards=1-pwr*pwr*pwr;
        Color energy=red?Pink:violet?Iris:black?new Color(255,0,32,0):Sky;
        Color light=red?new Color(255,159,126,0):violet?Lilac:black?Pink:Aqua;
        Color shade=red?Crimson:black?new Color(9,4,8):Night;
        float r=kind==Beat.RedHit?size:kind==Beat.Pull?128:kind==Beat.Frost?160*size:kind==Beat.Death?58:
             (core?134f:launch?91f:small?54f:87f)*size;
        if (kind==Beat.Frost)
        {
            float scale=outwards*r;
            Tex(2,p,scale*1.2f,scale*.25f,Aqua*(pwr*.75f));
            Tex(0,p,scale*2f,8+8*pwr,Aqua*(pwr*.65f));
            return;
        }
        if(blue && kind==Beat.Death)
        {
            for(int i=0;i<(full?52:22);i++)
            {
                var n=R(Rand(seed+i*6)*MathF.Tau);
                Vector2 b=p+n*(7+r*outwards*Rand(i+5))-Vector2.UnitY*(24*t*t);
                Tex(0,b,9*pwr,9*pwr,Sky*alpha);
                Line(b,b+new Vector2(1+3*pwr,0),1+2*pwr,(i%3==0?White:Aqua)*alpha);
            }
            return;
        }
        float wave=kind==Beat.Pull ? 1-E(t*1.43f) : outwards;
        float radius=r*(.18f+.85f*wave);
        float power=full?1:.54f;
        float sharp=1-E((t-.045f)/.27f);
        if (!small && !launch && full && (red || core || black))
            Vignette(shade,sharp*(core?.47f:.28f));
        if (!small)
        {
            Tex(0,p,r*(1.3f+outwards*.8f),r*(1.3f+outwards*.8f),shade*(alpha*(full?.72f:.35f)));
            if(core || red && !launch)
            {
                Tex(2,p,radius*1.23f,radius*1.16f,energy*(.8f*alpha),t*1.44f);
                Tex(2,p,radius*1.12f,radius*.92f,light*(.62f*alpha),-t*1.25f);
            }
            if(core || launch || black)
            {
                Tex(4,p,radius*.44f,radius*1.57f,light*(.94f*alpha),dir.ToRotation());
                Tex(4,p,radius*.38f,radius*1.32f,White*(.58f*alpha),dir.ToRotation());
            }
        }
        Tex(0,p,r*(.43f+.83f*wave),r*(.45f+.73f*wave),energy*(alpha*.64f*power));
        int count=full?(small?9:core?61:32):(small?5:14);
        for(int i=0;i<count;i++)
        {
            int s=seed*651+i*33;
            Vector2 v=R(MathF.Tau*Rand(s));
            if (launch) v=(v+dir*1.07f).SafeNormalize(dir);
            else if (core)v=(v+dir*.33f).SafeNormalize(dir);
            float ray=radius*(.39f+Rand(s+98)*(core?1.49f:1.14f));
            float length=MathF.Min(ray*.79f,r*(.18f+.57f*Rand(s+5))*pwr);
            float w=(small?1.3f:2.35f)+Rand(s+497)*r*.024f;
            Vector2 head=p+v*ray;
            Vector2 tail=head-v*length;
            if (kind==Beat.Pull)(tail,head)=(head,tail);
            if (!small && i%3==0) Needle(head,tail,w*2,shade*(alpha*.89f));
            Needle(head,tail,w,(i%3==0?energy:light)*(alpha*.84f));
            if(!small && i%3!=0) Needle(head,tail,w*.34f,White*(alpha*.93f));
            if(!small && full)
            {
                var q=head+N(v)*Rand(s+22)*14;
                Line(q,q+v*(2+Rand(s+662)*6),1+2*Rand(s+725),i%2==0?shade*alpha:light*alpha);
            }
        }
        if(!small && full && (red || core || black) && !launch)
        {
            int arcs=core?8:black?5:6;
            for(int i=0;i<arcs;i++)
            {
                int s=seed+481*i;
                Vector2 ray=R(i*(MathF.Tau/arcs)+Rand(s)*.78f);
                var a=p+ray*(r*.15f*wave);
                var b=p+ray*(r*(.74f+.55f*Rand(s+7))*(.39f+.76f*wave));
                Arc(a,b,r*(core?.67f:.48f),core?2.9f:2.26f,s+ticks/5,shade,light,alpha);
            }
        }
        Tex(0,p,r*(core?3.55f:2.23f),3f+r*.038f,light*(power*.93f*alpha),-.045f);
        Tex(0,p,r*(small?.61f:.98f),r*.58f,White*(power*.64f*sharp));
        if (!small && full)
        {
            Tex(0,p,r*.28f,r*.27f,White*(.74f*alpha));
            Tex(0,p,r*1.53f,1.9f,White*alpha,dir.ToRotation()-.46f);
        }
    }
}
