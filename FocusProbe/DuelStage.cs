using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;
using ReLogic.Graphics;
using Terraria.GameContent;
using static FocusProbe.ForceVfx;

namespace FocusProbe;

public sealed partial class FocusSystem
{
    private sealed partial class RooftopDuel
    {
        private static readonly Color Wine=new(46,5,21),Scarlet=new(202,15,37),Ink=new(12,5,21);
        private static readonly Color Heat=new(255,31,17,0),Saffron=new(255,124,26,0),
            White=new(255,240,201,0),Ruby=new(228,9,39,0),Cyan=new(91,224,255,0);
        private static Vector2 Size=>new(Main.screenWidth,Main.screenHeight);
        private static Vector2 Zoom=>Main.GameViewMatrix.Zoom;
        private static Vector2 Pin(float x,float y)=>Size*.5f+new Vector2(x-.5f,y-.5f)*Size/Zoom;
        private static Vector2 Dir(float a)=>new(MathF.Cos(a),MathF.Sin(a));
        private static Vector2 Normal(Vector2 v)=>new(-v.Y,v.X);
        private static float Fract(float f)=>f-MathF.Floor(f);
        private static float Rise(float z)=>Ease01(z);
        private static float Ramp(float a)=>Math.Clamp(a,0,1);
        private static float Hash(int i)
        {
            uint u=(uint)i*2654435761u;
            u=(u^(u>>16))*2246822519u;u=(u^(u>>13))*3266489917u;
            return (u^(u>>16))/4294967296f;
        }
        private static void Dot(Vector2 p,float s,Color c)=>Box(p.X-s*.5f,p.Y-s*.5f,s,s,c);
        private static void Wash(Color c)
        {
            var from=Pin(0,0);var area=Size/Zoom;
            Box(from.X-2,from.Y-2,area.X+4,area.Y+4,c);
        }
        private float Shrink=>Rules.Ended?1-Rise((age-7)/60f):1;
        private bool IsPortrait=>!Rules.Ended && !Held && !(game.ChargingPractice && game.voidRange) &&
            (beat==DuelBeat.Arrival && age<=76 || beat==DuelBeat.Shrine && age<=66);

        internal void EnvironmentLayer()
        {
            float timeF=time/60f;
            var u=Size/Zoom;
            var root=Pin(0,0);
            float floor=game.RoofY;
            float weight=Shrink;
            bool field=Rules.SinceShrine>=0;
            float full=(field ? Rise((Rules.SinceShrine-47)/37f):0)*weight;
            if (game.CityEnabled && full>0)
            {
                var centre=Pin(.5f,.5f);
                // Slow parallax, a low horizon, a ceiling that breathes inward.
                float scale=Math.Max((u.X+108)/temple.Width,(u.Y+120)/temple.Height);
                float zoom=1+.125f*(1-Rise((Rules.SinceShrine-49)/60f));
                var anchor=centre+new Vector2(Math.Clamp((ground.X-player.Center.X)*.039f,-42,42),
                    Math.Clamp((floor-centre.Y)*.094f,-41,41));
                Main.spriteBatch.Draw(temple,anchor,null,Color.White*full,0,
                    new Vector2(temple.Width*.5f,temple.Height*.5f),scale*zoom,SpriteEffects.None,0);
                // A thin bridge exactly on top of the collision row. The water
                // below has no hitbox. The two scene boundaries remain visible.
                float x0=ground.X-Main.screenPosition.X-680;
                Box(x0,floor,2032,9,Ink*full);
                Box(x0,floor,2032,1.8f,new Color(233,86,52)*full);
                Box(x0,floor+2,2032,1,Scarlet*full);
                for(int i=0;i<79;i++)
                {
                    float x=x0+i*26+3;
                    if(x<root.X-32||x>root.X+u.X)continue;
                    Box(x,floor+4,10+Hash(i)*15,1,Wine*full);
                    float a=full*(.42f+.28f*MathF.Sin(timeF*3+i*1.4f));
                    Box(x,floor+6,5+Hash(i)*12,1,Ruby*a);
                    if(i%4==2)
                    {
                        Rod(new Vector2(x,floor+10),new Vector2(x-7,floor+32),2,Ink*full);
                        Glare(new Vector2(x,floor+2),35,9,Heat*(.29f*a));
                    }
                }
                for(int i=0;i<(light?13:65);i++)
                {
                    float depth=Hash(i+190);
                    float x=Fract(Hash(i+579)+timeF*.005f);
                    float y=root.Y+u.Y*Hash(i+929);
                    if(y<=floor+17)continue;
                    float amp=.18f+.13f*MathF.Sin(timeF*2.4f+38*depth);
                    Box(root.X+x*u.X,y,depth*57+3,1,Heat*(amp*full));
                }
            }
            if(beat==DuelBeat.Shrine && age is >=38 and <91)
            {
                float y=Rise((age-38)/36f);
                float a=1-Rise((age-62)/26f);
                var p=position-Main.screenPosition;
                Wash(new Color(32,0,8)*(.64f*a));
                Tex(2,p,48+860*y,24+490*y,Ruby*(.6f*a),0);
                if(!light)Tex(4,p,87+621*y,50+523*y,White*(.47f*a),.15f);
                Glare(p,1030,3+70*(1-y),Heat*(.86f*a));
                if(!light && age is >=59 and <67)Wash(new Color(237,74,41,0)*(.27f*(67-age)/8f));
            }
            // Ember paths are functions of the encounter clock and hold
            // absolutely still when the player suspends this area.
            int n=light?26:field?154:57;
            for(int i=0;i<n;i++)
            {
                float h=Hash(i*397+30);
                float progress=Fract(timeF*(.08f+.16f*h)+Hash(102+i));
                float x=Fract(Hash(127*i+40)+h*.165f*progress+.021f*MathF.Sin(13*progress+42*h));
                float y=1-progress;
                Vector2 p=root+u*new Vector2(x,y);
                float alpha=weight*(.3f+.7f*h)*MathF.Sin(progress*MathF.PI);
                Color c=(i%5==0?Saffron:Heat)*(alpha*(field?1f:.68f));
                if(i%6==0 && !light)Glare(p,7,5,c*.46f);
                Rod(p,p+new Vector2(1+2*h,-1-h*h*5),1+(i%4==0?1:0),c);
            }
            if(Rules.Special && !extinguished && !Held)
                Warning(true);
        }

        private int Posture()
        {
            if(Rules.Ended || Reeling)return 11;
            if(beat is DuelBeat.WorldCut or DuelBeat.Furnace && Rules.Impact)return beat==DuelBeat.WorldCut?3:10;
            if(game.battleFrame-lastHit<4 && !Rules.Locked)return 11;
            switch(beat)
            {
                case DuelBeat.Arrival: return age<54?6:age<68?5:0;
                case DuelBeat.Dismantle:
                    int f=age<=29?age-18:age<=59?age-48:age<=85?age-76:age-93;
                    return f is >=-13 and <0?2:f is >=0 and <10?3:0;
                case DuelBeat.Cleave:return age<17?1:age<31?4:age<42?5:age<47?2:age<57?3:0;
                case DuelBeat.WorldCut: return age<18?4:age<63?6:age<104?2:age<126?3:0;
                case DuelBeat.Shrine:return age<55?6:7;
                case DuelBeat.Barrage:return age<26?7:age<132?2:0;
                case DuelBeat.Furnace:return age<42?8:age<115?9:age<155?10:0;
                default:return 0;
            }
        }
        private void Sprite(Vector2 p,int pose,Color c,bool stencil=false,float tilt=0,float scale=2)
        {
            var rect=new Rectangle(stencil?40:0,pose*32,40,32);
            Main.spriteBatch.Draw(act,p,rect,c,tilt,new Vector2(20,17.5f),scale,
                side>0?SpriteEffects.FlipHorizontally:SpriteEffects.None,0);
        }

        private Vector2 SpritePoint(int pose)
        {
            Vector2 p=position-Main.screenPosition;
            if(pose==0)p.Y-=MathF.Floor(MathF.Sin(time*.084f)+1);
            return new Vector2(MathF.Round(p.X),MathF.Round(p.Y));
        }
        private void DrawBoss()
        {
            var v=position-motion[0];
            int pose=Posture();
            float distance=MathF.Abs(ground.Y-position.Y-23f);
            bool dash=v.LengthSquared()>36 && !Held;
            var p=SpritePoint(pose);
            var shadow=new Vector2(p.X,game.RoofY);
            var energy=Held?Cyan:Heat;
            Glare(shadow,34+distance*.12f,6,Ink*.84f);
            Glare(shadow,37,3,energy*(distance>14?.32f:.66f));
            if(dash)
            {
                for(int i=7;i>=1;i-=2)
                {
                    float opacity=(8-i)*.06f;
                    var at=motion[i]-Main.screenPosition;
                    Sprite(at,pose,Ruby*opacity,true);
                    Sprite(at+Vector2.UnitY,pose,new Color(148,73,102)*opacity);
                    if(!light)
                        Needle(p+new Vector2(0,i*4-18),at+new Vector2(0,i*4-18),2.2f,Heat*opacity);
                }
            }
            if(beat==DuelBeat.Furnace && age<=115)Bow(p);
            if(beat==DuelBeat.WorldCut && age<DuelRules.CutHit && age>16)
            {
                float a=Rise((age-16)/72f);
                var h=p+new Vector2(16*side,-2);
                for(int j=0;j<(light?13:35);j++)
                {
                    float z=Fract(Hash(j+90)+age*.034f);
                    float angle=Hash(j+104)*6.28f+z*1.35f;
                    var r=Dir(angle);
                    var spot=h+r*((1-z)*(34+52*Hash(j))+4);
                    Needle(spot,spot-r*(6+14*z),.9f+a,(j%3==0?White:Heat)*(a*z));
                }
                Glare(h,35,26,Ruby*(.43f+.48f*a));
            }
            float angleBody=dash?.09f*side:0;
            float hit=1-Rise((game.battleFrame-lastHit)/7f);
            Glare(p,53,64,Ink*.63f);
            Sprite(p-new Vector2(side*1.6f,0),pose,(Held?Cyan:Ruby)*.42f,true,angleBody);
            Sprite(p,pose,Held?new Color(145,202,255):Color.White,false,angleBody);
            if(hit>0)Sprite(p,pose,(light?Saffron:White)*hit,true,angleBody);
            var eye=p+new Vector2((pose==4?9:6)*side,-14+(pose==4?6:pose==5?4:0));
            Glare(eye,8,4,energy*.63f);
            if(beat==DuelBeat.Cleave && age is >=10 and <43 || beat==DuelBeat.Shrine && age is >=51 and <72 ||
                Rules.Locked && Rules.Countdown<18)
            {
                Glare(eye,34,1.6f,energy*.88f);
                Dot(eye,2,White);
            }
        }
        internal void Playfield()
        {
            if(Rules.Ended){Ending();return;}
            if(beat==DuelBeat.Barrage)Curtain();
            foreach(var entry in blades)
            {
                if(!entry.Active)continue;
                if(entry==arrow)ArrowTrail(entry.P);
                else FlyingBlade(entry.P);
            }
            DrawBoss();
            if(beat==DuelBeat.Cleave && age is >=31 and <=65)CloseCut();
            if(Rules.Special && time-landed is >=0 and <67)
            {
                if(beat==DuelBeat.WorldCut)Rend();
                else if(flameHit)Blast();
            }
        }
        internal void OverSpells()
        {
            if(Rules.Ended)return;
            // A heavyweight remains at its true position even inside Blue.
            // Paint the same pose over the core so its outline survives a pulse.
            if(game.trial.Blue?.Active==true)
            {
                float alpha=Rise((70-Vector2.Distance(game.PracticeCenter,position))/22f);
                if(alpha>0)
                {
                    int pose=Posture();
                    var p=SpritePoint(pose);
                    float hit=1-Rise((game.battleFrame-lastHit)/6f);
                    Sprite(p-Vector2.UnitX*2,pose,Cyan*(alpha*.62f),true);
                    Sprite(p+Vector2.UnitX*2,pose,Cyan*(alpha*.62f),true);
                    Sprite(p,pose,new Color(4,13,53)*(.96f*alpha),true);
                    Sprite(p,pose,new Color(150,192,245)*(.85f*alpha));
                    if(hit>0)Sprite(p,pose,Cyan*(alpha*hit*(light?.24f:.53f)),true);
                }
            }
            if(!light)GuardVisuals.Breach(injuredAt-Main.screenPosition,game.battleFrame-injured);
            if (Rules.Special && !extinguished && !Held)Warning(false);
        }
    }
}
