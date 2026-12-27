using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;
using Terraria.GameContent;
using ReLogic.Graphics;
using static FocusProbe.ForceVfx;
using System.Globalization;

namespace FocusProbe;

public sealed partial class FocusSystem
{
    private sealed partial class RooftopDuel
    {
        private const string Glyphs="两面宿傩伏魔御厨子领域展开世界斩解捌灶胜负诅咒之王高压决战五条悟";
        private string hpText;
        private int displayed=-1;
        private static readonly Color Gold=new(255,208,139),Pearl=new(255,240,211);
        private void Word(string word,Vector2 center,float size,float space,Color color,float a,float skew=0f)
        {
            float span=(word.Length-1)*space*.5f;
            for(int i=0;i<word.Length;i++)
            {
                int index=Glyphs.IndexOf(word[i]);if(index<0)continue;
                var src=new Rectangle(index%8*112,index/8*112,112,112);
                float x=(i*space-span)*size;
                Vector2 offset=new(x,x*skew);
                Vector2 pivot=new(56,56);
                Vector2 c=center+offset;
                Main.spriteBatch.Draw(script,c+new Vector2(2,2),src,Ink*a,0,pivot,size/112,SpriteEffects.None,0);
                Main.spriteBatch.Draw(script,c,src,color*a,0,pivot,size/112,SpriteEffects.None,0);
            }
        }
        private void Insert()
        {
            float w=Main.screenWidth/Zoom.X,h=Main.screenHeight/Zoom.Y;
            bool entry=beat==DuelBeat.Arrival;
            float show=Rise((age-1)/10f);
            float fading=Rise((age-(entry?60:48))/16f);
            float progress=Rise(age/67f);
            float q=show*(1-fading);
            if(q<.008f)return;
            Vector2 origin=Pin(.5f,entry?.234f:.216f);
            float height=Math.Min((entry?.158f:.141f)*h,.145f*w)*q;
            Texture2D art=entry?arrival:portrait;
            float scale=w/art.Width*(.995f+.072f*progress+.085f*fading);
            int cy=(int)(entry?503+15*progress:365-45*progress);
            int hh=Math.Max(1,Math.Min(cy-1,(int)(height/scale)));
            int source=Math.Min(art.Width,(int)(w/scale)+2);
            var rect=new Rectangle((art.Width-source)/2,cy-hh,source,2*hh);
            Wash(Ink*(.26f*q));
            Box(origin.X-w*.5f,origin.Y-height-8,w,2*height+16,Ink*q);
            Main.spriteBatch.Draw(art,origin,rect,Color.White*q,0,
                new Vector2(rect.Width*.5f,hh),scale,SpriteEffects.None,0);
            for(int s=-1;s<=1;s+=2)
            {
                Vector2 cut=origin+new Vector2(0,s*(height+2));
                Rod(cut-Vector2.UnitX*w*.5f,cut+Vector2.UnitX*w*.5f,2.4f,Scarlet*q);
                Glare(cut-Vector2.UnitX*w*(s*.47f-progress*s*.58f),w*.43f,8,Heat*q);
                Rod(cut-new Vector2(w*.31f*s,0),cut+new Vector2(w*.46f*s,0),.78f,Gold*q);
                for(int i=0;i<(light?3:17);i++)
                {
                    float u=Fract(Hash(i+317*s)+time*.025f);
                    float x=(u-.5f)*w;
                    var p=cut+new Vector2(x,Hash(i)*s*12);
                    Rod(p,p-new Vector2((36+Hash(i*321)*89)*s,0),1+Hash(i),Heat*q*(1-u));
                }
            }
            Vector2 focus=origin+new Vector2(((entry?1165:1181)-art.Width*.5f)*scale,((entry?392:265)-cy)*scale);
            if(Math.Abs(focus.Y-origin.Y)<height-7)
            {
                Glare(focus,w*.095f,2.8f,Heat*(q*.99f),-.09f);
                Glare(focus,15,12,Ruby*q);
                Dot(focus,2.6f,White*q);
            }
            float z=Math.Min(w/1080,h/720);
            Vector2 title=origin+new Vector2(w*(-.302f-.06f*(1-show)),h*.022f);
            float a=Rise((age-6)/9f)*(1-fading);
            if(a>0)
            {
                Glare(title,240*z,95*z,Ink*(.94f*a));
                var top=title-new Vector2(32,52)*z;
                Word(entry?"诅咒之王":"领域展开",top,21*z,1.29f,Gold,a,-.08f);
                Word(entry?"两面宿傩":"伏魔御厨子",title,(entry?78:64)*z,.94f,Pearl,a,-.085f);
                var mark=title+new Vector2(-138,50)*z;
                Needle(mark,mark+new Vector2(293,-25)*z,3.4f*z,Heat*a);
                Rod(mark,mark+new Vector2(117,-10)*z,.74f*z,White*a);
            }
        }
        private void Health()
        {
            float w=Main.screenWidth/Zoom.X,h=Main.screenHeight/Zoom.Y;
            float z=Math.Clamp(Math.Min(w/1080,h/720),.72f,1.7f);
            float a=Rise(age/16f);
            if(beat!=DuelBeat.Arrival)a=1;
            if(Rules.Ended)a=1-Rise((age-20)/38f);
            if(a<=0)return;
            int life=beat==DuelBeat.Victory ? 0 : Math.Max(0,Boss.life);
            float value=life/(float)initialHealth,trail=trailLife/(float)initialHealth;
            if(beat==DuelBeat.Victory)trail*=1-Rise((age-6)/19f);
            float span=MathF.Min(w*.62f,574*z);
            Vector2 mid=Pin(.5f,.913f);
            float x=mid.X-span*.5f,y=mid.Y;
            Glare(mid,span*.81f,63*z,new Color(9,3,16)*(.94f*a));
            Color c=Held?Cyan:Heat;
            Rod(new(x-20*z,y),new(x+span+20*z,y),8*z,Ink*a);
            Box(x,y-2*z,span,5*z,Wine*a);
            Box(x,y-2*z,span*trail,4*z,Gold*(a*.77f));
            Box(x,y-2*z,span*value,5*z,(Held?new Color(72,154,239):Scarlet)*a);
            Box(x,y-2*z,span*value,1.42f*z,(Held?Pearl:new Color(255,124,64))*a);
            Glare(new(x+span*value,y),16*z,6*z,c*(a*.84f));
            for(int i=0;i<=2;i++)
                Box(x+i*span*.5f-1,y-4*z,1,8*z,Gold*(.58f*a));
            for(int s=-1;s<=1;s+=2)
            {
                Vector2 edge=mid+new Vector2(s*(span*.5f+12*z),0);
                var d=new Vector2(1,1)*6*z;
                var b=new Vector2(1,-1)*6*z;
                Rod(edge-d,edge+b,1,Gold*a);
                Rod(edge+d,edge-b,1,Gold*a);
                Rod(edge-d,edge-b,1,Gold*a);
                Rod(edge+d,edge+b,1,Gold*a);
                Rod(edge,edge+new Vector2(s*32*z,0),1.2f*z,Gold*a);
                Dot(edge,4*z,c*a);
            }
            Word("两面宿傩",new Vector2(x+55*z,y-23*z),24*z,1.1f,Pearl,a);
            if(High)Word("高压",new Vector2(x+137*z,y-22*z),17*z,1.16f,Gold,a);
            if(life!=displayed)
            {
                displayed=life;
                hpText=life.ToString("N0",CultureInfo.InvariantCulture)+"  /  "+initialHealth.ToString("N0",CultureInfo.InvariantCulture);
            }
            var font=FontAssets.CombatText[0].Value;
            float scale=.79f*z;
            var at=new Vector2(x+span,y-21*z);
            var size=font.MeasureString(hpText);
            var pivot=new Vector2(size.X,size.Y*.5f);
            Main.spriteBatch.DrawString(font,hpText,at+new Vector2(1,2),Ink*a,0,pivot,scale,SpriteEffects.None,0);
            Main.spriteBatch.DrawString(font,hpText,at,(Held?new Color(182,241,255):Pearl)*a,0,pivot,scale,SpriteEffects.None,0);
        }
        private int priorHero=-1,priorLimit;
        private string heroLabel;
        private void Hero()
        {
            if(Main.playerInventory || Main.mapFullscreen || Main.ingameOptionsWindow)return;
            float z=Math.Clamp(Math.Min(Size.X/(1080*Zoom.X),Size.Y/(720*Zoom.Y)),.62f,1.65f);
            int life=Math.Clamp(player.statLife,0,player.statLifeMax2);
            int cap=Math.Max(1,player.statLifeMax2);
            if(priorHero!=life || priorLimit!=cap)
            {
                priorHero=life; priorLimit=cap;
                heroLabel=life.ToString(CultureInfo.InvariantCulture)+" / "+cap.ToString(CultureInfo.InvariantCulture);
            }
            var anchor=Pin(.965f,.055f);
            var p=anchor-new Vector2(202*z,0);
            float fill=life/(float)cap;
            Color accent=fill<.28f?new Color(255,72,61):new Color(86,212,255);
            Glare(p+new Vector2(100*z,-10*z),200*z,48*z,Ink);
            Rod(p,anchor,9*z,Ink);
            Rod(p,anchor,4*z,new Color(45,42,79));
            if (life>0)
            {
                Vector2 tip=Vector2.Lerp(p,anchor,fill);
                Rod(p,tip,4*z,accent);
                Rod(p-Vector2.UnitY*z,tip-Vector2.UnitY*z,1.17f*z,White);
                Glare(tip,17*z,7*z,Cyan*.8f);
            }
            Word("五条悟",p+new Vector2(31,-16)*z,20*z,1.12f,new Color(196,235,255),1);
            // Hand-drawn crossed loop communicates that there is no mana gate.
            var origin=p-new Vector2(20*z,0);
            Vector2 prev=origin;
            for(int i=1;i<=28;i++)
            {
                float t=MathHelper.TwoPi*i/28;
                var q=origin+new Vector2(11*MathF.Sin(t),5*MathF.Sin(2*t))*z;
                Rod(prev,q,1.61f*z,Cyan);prev=q;
            }
            Glare(origin,30*z,12*z,Cyan*.36f);
            var font=FontAssets.CombatText[0].Value;
            float scale=.78f*z;
            var at=anchor-new Vector2(0,15*z);
            var size=font.MeasureString(heroLabel);
            var pivot=new Vector2(size.X,size.Y*.5f);
            Main.spriteBatch.DrawString(font,heroLabel,at+new Vector2(1,1),Ink,0,pivot,scale,SpriteEffects.None,0);
            Main.spriteBatch.DrawString(font,heroLabel,at,new Color(226,248,255),0,pivot,scale,SpriteEffects.None,0);
        }
        internal void Overlay()
        {
            if(IsPortrait)Insert();
            Health();
            Hero();
            float z=Math.Clamp(Math.Min(Size.X/(1080*Zoom.X),Size.Y/(720*Zoom.Y)),.65f,1.8f);
            if(Rules.Special && !Held && !extinguished && age>=4 && !(game.ChargingPractice && game.voidRange))
            {
                float f=Rise(age/15f)*(1-Rise((age-(beat==DuelBeat.WorldCut?94:115))/12f));
                if(f>.01f)
                {
                    var label=Pin(.5f,.205f);
                    Glare(label,179*z,61*z,Ink*(.86f*f));
                    string key=beat==DuelBeat.WorldCut?"世界斩":"灶 开";
                    Word(key,label,(Rules.Locked?44:38)*z,1.1f,Rules.Locked?Pearl:Gold,f,-.08f);
                    for(int i=-1;i<=1;i+=2)
                    {
                        Vector2 p=label+Vector2.UnitX*(81*z*i);
                        Needle(p+Vector2.UnitX*i*100*z,p,1.4f*z,(Rules.Locked?Saffron:Heat)*f);
                        Dot(p,3.1f*z,Gold*f);
                    }
                }
            }
            if(!Rules.Ended || age<24)return;
            float fade=Rise((age-24)/16f);
            float zoom=z*(1+.53f*(1-fade));
            var center=Pin(.5f,.29f);
            bool win=beat==DuelBeat.Victory;
            float idle=1-.56f*Rise((age-114)/45f);
            Glare(center,256*z,77*z,Ink*(fade*.91f));
            for(int i=-1;i<=1;i+=2)
                Needle(center+new Vector2(i*(52+149*fade),0)*z,center+new Vector2(i*41,0)*z,
                    2.4f*z,(win?White:Heat)*(fade*idle));
            Word(win?"胜":"负",center,93*zoom*idle,1,win?Pearl:Gold,fade,-.08f);
        }
    }
}
