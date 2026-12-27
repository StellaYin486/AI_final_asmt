using System;
using Microsoft.Xna.Framework;
using Terraria;
using static FocusProbe.ForceVfx;

namespace FocusProbe;

public sealed partial class FocusSystem
{
    private sealed partial class RooftopDuel
    {
        private void FlyingBlade(Projectile p)
        {
            Vector2 at=p.Center-Main.screenPosition;
            var d=p.velocity.SafeNormalize(Vector2.UnitX);
            var n=Normal(d);
            bool ice=game.VoidHeld(p);
            Color c=ice?Cyan:Heat;
            float speed=14+(p.identity%4)*2, reach=13+p.identity%5;
            Glare(at,17,23,c*.45f,d.ToRotation());
            Vector2 prev=at-n*reach-d*speed;
            for(int i=1;i<=8;i++)
            {
                float t=i/4f-1;
                Vector2 q=at+n*(t*reach)-d*(t*t*speed);
                float v=1-MathF.Abs(t)*.82f;
                Rod(prev-d*1.2f,q-d*1.2f,3.4f*v+.5f,ice?new Color(42,67,132):Wine);
                Rod(prev,q,2.8f*v,c*.89f);
                Rod(prev+d*.6f,q+d*.6f,v+.56f,White);
                if(i%2==0)Needle(q-d*(13+19*v),q,1.1f,c*(v*.73f));
                prev=q;
            }
        }

        private void CloseCut()
        {
            // A hand-sized pivot with three swings of very different arcs.
            var hand=position-Main.screenPosition+new Vector2(side*18,-2);
            for(int j=0;j<4;j++)
            {
                float a=(age-31-j*5f)/11f;
                if(a<0 || a>1)continue;
                float fade=(1-Rise((a-.28f)/.72f));
                float angle=-1.62f+a*1.1f;
                Vector2 at=hand;
                for(int i=0;i<=18;i++)
                {
                    float u=i/18f,r=21+9*a+4*(j%3);
                    var b=Dir(angle+u*2f);
                    b*=new Vector2(side,j%2==0?1:-1);
                    var q=hand+b*r;
                    if(i>0)
                    {
                        float w=MathF.Sin(u*MathF.PI)*fade;
                        Rod(at,q,w*8,Ink*(.85f*fade));
                        Rod(at,q,w*4.5f,Heat*(.94f*fade));
                        Rod(at,q,w*1.3f,White*fade);
                    }
                    at=q;
                }
            }
        }

        private void Curtain()
        {
            // The needle-thin traces are confined to the distance. Only
            // crescents travelling in front of the fighters are solid shots.
            var mid=Pin(.5f,.5f);
            var size=Size/Zoom;
            for (int i=0;i<(light?5:19);i++)
            {
                float t=Fract(Hash(i+110)+age/48f);
                float q=Ramp(t*6)*(1-Rise((t-.31f)/.68f));
                int sign=i%2==0?1:-1;
                var a=mid+new Vector2((Hash(i+120)-.5f)*size.X,0);
                a.Y+=(Hash(i+770)-.5f)*size.Y*.72f;
                var d=Dir(sign*(.42f+Hash(i)*.49f));
                float r=size.X*(.05f+.76f*Rise(t*3));
                float power=q*(light?.19f:.39f);
                Rod(a-d*r,a+d*r,1.9f,Ink*(q*.74f));
                Rod(a-d*r,a+d*r,.95f,(i%7==1?White:Ruby)*power);
                Glare(a+d*(r*.44f),104,4,Ruby*(power*.79f),d.ToRotation());
            }
        }
        private void Warning(bool under)
        {
            bool cut=beat==DuelBeat.WorldCut;
            if(!Rules.Targeting && !Rules.Locked)return;
            float t=Rules.Locked?1-Rules.Countdown/(float)(cut?DuelRules.CutHit-DuelRules.CutLock:DuelRules.FireHit-DuelRules.FireLock):0;
            float snap=Rise((age-(cut?DuelRules.CutLock:DuelRules.FireLock))/7f);
            float alpha=Rise(age/12f)*(.51f+.49f*snap);
            var p=target-Main.screenPosition;
            float pulse=light?.5f:.5f+.5f*MathF.Sin(time*.18f);
            if(under && t>.81f)Wash(new Color(15,3,10)*(Rise((t-.81f)/.19f)*(light?.12f:.36f)));
            if(cut)
            {
                var v=new Vector2(Rules.Slope,1);
                var direction=Vector2.Normalize(v);
                var start=p-v*1450;var end=p+v*1450;
                float hw=DuelRules.CutHalfWidth;
                if(under)
                {
                    Rod(start,end,2*hw/v.Length(),new Color(171,6,27)*(.18f+.13f*t)*alpha);
                    Glare(p,662,68,Ruby*((.28f+.19f*t)*alpha),v.ToRotation());
                }
                else
                {
                    for (int side=-1;side<=1;side+=2)
                    {
                        var offset=new Vector2(hw*side,0);
                        Rod(start+offset,end+offset,2.7f,Ink*alpha);
                        Rod(start+offset,end+offset,1.1f,(Rules.Locked?Saffron:Ruby)*alpha);
                        float y=game.RoofY-p.Y;
                        var ground=p+v*y+offset;
                        Glare(ground,17,7,Heat*alpha);
                        Rod(ground-new Vector2(0,7),ground+new Vector2(0,4),2.2f,White*alpha);
                        for(int i=0;i<12;i++)
                        {
                            float q=Fract(time*.013f+i/12f);
                            var m=p+offset+direction*((q-.5f)*906*side);
                            Rod(m,m+direction*side*(8+10*pulse),1.75f,White*(.74f*alpha));
                        }
                        var near=p+direction*side*(44+165*(1-t));
                        Rod(near,near+direction*side*44,2.25f,White*(alpha*.95f));
                        for(int j=-1;j<=1;j+=2)
                            Rod(near,near+(direction*12+Normal(direction)*j*7)*side,2,White*alpha);
                    }
                    Rod(start,end,.72f+1.6f*t,(Rules.Locked?White:Heat)*(alpha*(.22f+.19f*t)));
                }
            }
            else
            {
                float r=DuelRules.FireRadius;
                if(under)
                {
                    Glare(p,1.7f*r,1.7f*r,Saffron*(.28f*alpha));
                    Tex(2,p,1.04f*r,1.04f*r,Heat*(.21f*alpha),time*.025f);
                }
                else
                {
                    Tex(4,p,r/.826f,r/.826f,(Rules.Locked?Saffron:Heat)*(.57f*alpha));
                    Tex(4,p,r*(1-t)/.826f,r*(1-t)/.826f,White*(.34f*alpha));
                    Glare(p,1.6f*r,2+2*t,Saffron*(.86f*alpha));
                    for(int i=0;i<8;i++)
                    {
                        float a=i*.78539816f+time*.017f;
                        var e=Dir(a);
                        var n=Normal(e);
                        var q=p+e*r;
                        Rod(q,q+e*10+n*4,1.7f,White*alpha);
                        Rod(q,q+e*10-n*4,1.7f,White*alpha);
                    }
                    if(Arrow==null && age<DuelRules.FireLaunch && Rules.Locked)
                    {
                        var h=position-Main.screenPosition+new Vector2(side*36,0);
                        Rod(h,p,1,(age%14<9?Saffron:Heat)*alpha*.63f);
                    }
                }
            }
        }

        private void Rend()
        {
            float k=time-landed;
            if(k>49)return;
            var p=attack-Main.screenPosition;
            var d=Vector2.Normalize(new Vector2(Rules.Slope,1));var n=Normal(d);
            float a=1-Rise((k-5)/42f);
            float burst=1-Rise(k/14f);
            float open=Rise((k+1)/6f);
            float width=1+(16+19*open)*a;
            if(k<6 && !light)Wash(new Color(61,0,14)*.52f);
            for(int i=0;i<(light?5:20);i++)
            {
                float z=Hash(i+855)*2-1;
                float jit=Hash(i+678);
                float v=70+80*jit;
                var c=p+d*z*417+n*(z+jit-.48f)*width*1.92f;
                var span=(v+94*burst)*d;
                Needle(c-span,c+span,(.4f+4.8f*jit)*a,(i%5==0?White:Heat)*a);
            }
            Glare(p,1202,width*4,Ruby*(a*.91f),d.ToRotation());
            Rod(p-d*1450,p+d*1450,width*1.86f,Ink*a);
            for(int s=-1;s<=1;s+=2)
            {
                Vector2 prev=default;
                for(int j=-34;j<=34;j++)
                {
                    var anchor=p+d*(j*16f);
                    var b=anchor+n*s*width*(.78f+.77f*Hash(j+451*s));
                    if(j>-34)
                    {
                        Rod(prev,b,5*a,Heat*(.93f*a));
                        Rod(prev,b,1.55f*a,White*(.91f*a));
                    }
                    if((j+38)%4==0)
                        Needle(b+new Vector2(1,0),b+(n*28*s+d*(55*Hash(j+349)-25))*a,3*a,Heat*a);
                    prev=b;
                }
            }
            Rod(p-d*1450,p+d*1450,1.1f+19*burst,White*a);
            Glare(p,344,6+49*burst,Heat*(.91f*a));
            Glare(p,310,6,White*burst);
            if(!light)
            for(int j=0;j<71;j++)
            {
                float s=j%2==0?1:-1;
                var q=p+d*((Hash(j+50)-.5f)*655+(k-7)*1.6f)+n*s*(width+MathF.Sqrt(k)*Hash(j+217)*31);
                var v=Dir(Hash(j+893)*5+k*.12f);
                Rod(q,q+v*(4+9*Hash(j)),2.7f,Ink*a);
                Rod(q,q+v*(2+6*Hash(j)),1.3f,(j%4==0?White:Heat)*a);
            }
        }
    }
}
