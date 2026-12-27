using System;
using Microsoft.Xna.Framework;
using Terraria;
using static FocusProbe.ForceVfx;

namespace FocusProbe;

public sealed partial class FocusSystem
{
    private sealed partial class RooftopDuel
    {
        private void Bow(Vector2 p)
        {
            float u=Rise((age-4)/53f);
            float draw=Rise((age-38)/73f);
            var d=(target-position).SafeNormalize(new Vector2(side,0));
            var n=Normal(d);
            Vector2 origin=p+new Vector2(side*25,-4);
            float a=age*.046f;
            float r=32+29*u;
            var tail=origin-d*(17+41*draw);
            var head=origin+d*(40-13*draw);
            var white=(Held?Cyan:White)*u;
            var bright=(Held?Cyan:Saffron)*u;
            var red=(Held?Cyan:Heat)*u;
            for(int s=-1;s<=1;s+=2)
            {
                Vector2 last=origin;
                for(int i=1;i<=22;i++)
                {
                    float f=i/22f;
                    var q=origin+n*s*r*f-d*(f*f*(18+5*u)+MathF.Sin(f*9)*3);
                    float thickness=(1-f*.73f)*u;
                    Rod(last,q,8.3f*thickness,red*.67f);
                    Rod(last,q,3.6f*thickness,bright*.96f);
                    Rod(last,q,1.15f,white);
                    if(i>4 && i%5==0)Needle(q,q-d*15-n*s*7,1.72f,bright);
                    last=q;
                }
                var stretch=Vector2.Lerp(last,tail,u);
                Rod(last,stretch,1.23f,white);
                for(int j=0;j<3;j++)
                {
                    var tip=head-d*(j*6);
                    Needle(tip,tip-d*18+n*(s*(3+3*j)),2.1f,bright);
                }
            }
            Needle(tail,head,6+3*draw,red);
            Rod(tail,head,1.43f+1.8f*draw,white);
            Glare(origin,84+36*draw,39+35*draw,red*.52f);
            Glare(head,44,23,bright*(.4f+.49f*draw));
            Glare(head,38,1.9f,white);
            for(int j=0;j<(light?14:50);j++)
            {
                float z=Fract(Hash(j+114)+.025f*age);
                float lat=Hash(j+313)*2-1;
                var ray=Dir(Hash(j+664)*6.28f+.81f*MathF.Sin(a+lat*5));
                var q=head-ray*(1-z)*(56+71*Hash(j+16))*u;
                Rod(q,q+ray*(2+8*z),1+(j%3)*.5f,(j%2==0?bright:red)*z);
            }
        }
        private void ArrowTrail(Projectile shot)
        {
            Vector2 p=shot.Center-Main.screenPosition,d=shot.velocity.SafeNormalize(Vector2.UnitX);
            Vector2 n=Normal(d);
            bool frozen=game.VoidHeld(shot);
            var flame=frozen?Cyan:Saffron;
            var red=frozen?new Color(29,85,219,0):Heat;
            float t=shot.timeLeft*.26f;
            float len=MathF.Min(182,Vector2.Distance(fireSource,shot.Center)+30);
            for(int j=0;j<(light?5:15);j++)
            {
                float y=2*Hash(j+712)-1;
                var from=p-d*(len*(.31f+.68f*Hash(j+32)))+n*(y*21+MathF.Sin(j+t)*5);
                Needle(from,p+n*y*5,2.4f+6*Hash(j+54),(j%4==0?flame:red)*.67f);
            }
            Glare(p,92,76,red*.9f);
            Glare(p,45,39,flame*.93f);
            Needle(p-d*len*.9f,p+d*3,4.5f,White);
            for(int s=-1;s<=1;s+=2)
                Rod(p+d*5,p-d*13+n*(s*8),2.2f,White);
            Glare(p,92,3,White*.83f,.02f);
        }
        private void Blast()
        {
            int k=time-landed;
            if(k>=65)return;
            float shut=Rise((k-23)/42f);
            float f=1-shut;
            float hit=1-Rise(k/13f);
            float grow=1-MathF.Exp(-.175f*(k+1));
            float reach=DuelRules.FireRadius;
            Vector2 p=attack-Main.screenPosition;
            float width=reach*(.7f+.52f*grow)*f;
            Glare(p,460,302,Ruby*(f*.87f));
            if(!light && k<8)Wash(new Color(251,114,33,0)*(.37f*hit));
            for(int s=-1;s<=1;s+=2)
            {
                var edge=p+new Vector2(s*width*.78f,0);
                Glare(edge,146,123,Heat*(f*.68f));
                for(int j=0;j<(light?7:22);j++)
                {
                    float rise=Hash(j+112*s);
                    float z=Fract(Hash(j+33*s)+k*.049f);
                    float x=width*(.14f+.85f*rise)*s;
                    Vector2 foot=p+new Vector2(x,-z*z*79*grow+27);
                    Vector2 apex=foot+new Vector2(s*(29*rise-17+z*35),-(91+Hash(j+65*s)*252)*(1-z*.54f)*grow*f);
                    Needle(apex,foot,(3+18*rise)*f,Heat*(.6f*f));
                    Needle(apex*.74f+foot*.26f,foot,(2+9*rise)*f,Saffron*(.87f*f));
                    if(j%4==0)Needle((apex+foot)*.5f,foot,3*f,White*(.92f*f));
                }
            }
            Glare(p,155,164,Saffron*(.86f*f));
            Glare(p-new Vector2(0,grow*74),width*.78f,270*grow,White*(.91f*f));
            Glare(p,454,7+30*hit,White*(hit+.28f*f));
            for(int i=0;i<3;i++)
            {
                float a=Ramp((k-5*i)/32f);
                float z=1-(1-a)*(1-a);
                float r=46+321*z;
                float power=MathF.Sin(a*MathF.PI)*f;
                var mid=p-new Vector2(0,i*47*z-15);
                Tex(2,mid,r,r*(.14f+.1f*i),Saffron*power,.03f-i*.04f);
                Tex(4,mid,r,r*(.14f+.1f*i),White*(power*.8f),.03f-i*.04f);
            }
            // Ballistic debris moves on the same clock as the blast, with
            // hot up-facing edges and dark backs silhouetted against the fire.
            for(int j=0;j<(light?23:114);j++)
            {
                float t=k-Hash(900+j)*11;if(t<0)continue;
                var velocity=Dir(-.25f-2.68f*Hash(13*j+71))*(2+11*Hash(j*351+73));
                var c=p+velocity*t+Vector2.UnitY*.153f*t*t;
                var v=Dir(j+t*.13f)*(.5f+Hash(4010+j)*9);
                Rod(c,c+v,3.25f,Ink*f);
                Rod(c-Vector2.UnitY,c+v-Vector2.UnitY,1.3f,(j%4==0?White:Saffron)*f);
            }
        }
        private void Ending()
        {
            if(age>86)return;
            bool win=beat==DuelBeat.Victory;
            float t=Rise((age-3)/64f);
            float f=1-Rise((age-7)/37f);
            Vector2 p=ending-Main.screenPosition;
            Sprite(p,win?11:0,Color.White*f);
            if(!win)return;
            Sprite(p,11,White*(f*.8f),true);
            Glare(p,96,8,White*f,-.29f);
            Glare(p,73,78,Ruby*(.75f*f));
            for(int i=0;i<(light?28:138);i++)
            {
                float x=Hash(38*i+219)*28-14,y=Hash(i+21)*50-25;
                float drift=MathF.Sin(i+age*.12f)+6;
                var d=new Vector2(x,y);
                var q=p+d+t*new Vector2(x*drift,-72-127*Hash(5*i+797)+y*2);
                var c=(i%3==0?White:i%3==1?Saffron:Heat)*(1-t);
                if(i%4==0)Glare(q,7,4,c*.6f);
                Dot(q,1+Hash(i+319)*2,c);
            }
        }
    }
}
