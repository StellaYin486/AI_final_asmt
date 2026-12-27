using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;
using Terraria.ModLoader;

namespace FocusProbe;
public sealed partial class FocusSystem
{
    private void DrawBattleBackdrop()
    {
        if (Cinematic)
        {
            // Hold the contact halo behind the actor. Only the near edge,
            // fragments and contact spark pass in front of their shoulders.
            foreach(var beat in beats)
            {
                int age=battleFrame-beat.Born;
                if(age<0 || age>=20)continue;
                if (beat.Kind is Beat.CoreHit or Beat.RedHit or Beat.Black)
                    ForceVfx.Pressure(beat.Kind,beat.At-Main.screenPosition,beat.Axis,age,beat.Seed,beat.Size);
            }
        }
        if (ChargingPractice && Active)
            ForceVfx.Charging(CastAnchor()-Main.screenPosition,trial.Skill,trial.Seconds(Now),trial.Glow(Now),Cinematic);
        for (int i=0;i<trial.Effects.Count;i++)
        {
            var e=trial.Effects[i];
            if (e.Blue?.Active==true)
                ForceVfx.Orbit(Xna(e.Blue.Center)-Main.screenPosition,e.Blue.Ticks/60f,e.Blue.Axis(Now),Cinematic);
            if (e.Purple!=null)ForceVfx.Passage(e.Purple,Cinematic);
        }
    }

    private void DrawBattleFront()
    {
        // Launch trails and contact splinters are distinct from persistent bolts.
        foreach (var b in beats)
        {
            var p=b.At-Main.screenPosition;
            if (p.X<-700 || p.Y<-700 || p.X>Main.screenWidth+700 || p.Y>Main.screenHeight+700)continue;
            ForceVfx.Response(b.Kind,p,b.Axis,b.Size,battleFrame-b.Born,b.Seed,Cinematic);
        }
        foreach(var e in trial.Effects)
            if (e.Purple!=null)ForceVfx.Heart(e.Purple);
        if (trial.Blue?.Active==true) Captives(trial.Blue);
        duel?.OverSpells();
        DrawInfinity();
        DrawTargetGauges();
        DrawFigures();
        duel?.Overlay();
        if (ChargingPractice && voidRange && Active)
            DomainVisuals.Portrait(trial.Seconds(Now),Cinematic);
    }
}

internal static partial class DomainVisuals
{
    // The opening contains no text or UI. Sample the approved frontal illustration
    // directly from the concept sheet. Its eyes, fingers and crop share one transform.
    internal static void Portrait(float time,bool full)
    {
        EnsureAtlas();
        Texture2D portrait=SorcererLayer.Portrait;
        if(portrait==null || portrait.IsDisposed)return;
        float enter=Smooth((time+.01f)/.21f), aperture=Smooth((time+.013f)/.14f);
        float focus=Smooth((time-.21f)/1.07f), release=Smooth((time-1.34f)/.16f);
        float opacity=aperture*(1f-.42f*release);
        Vector2 screen=new(Main.screenWidth,Main.screenHeight), zoom=Main.GameViewMatrix.Zoom;
        Vector2 At(float x,float y)=>screen*.5f+(new Vector2(x,y)-screen*.5f)/zoom;
        float w=screen.X, h=screen.Y;
        float middle=h*(.256f-.027f*(1-enter));
        float halfHeight=MathF.Min(.152f*h,.15f*w)*aperture*(1-.12f*release);
        float left=w*.5f;
        float magnify=MathF.Max(.0001f,Math.Min(w/852f,h/483f))*(.9f+.135f*focus+.15f*release);
        float close=Smooth((time-.68f)/.51f);
        int cy=210-(int)(close*16);
        int height=Math.Clamp((int)(halfHeight/magnify),1,Math.Min(cy-4,428-cy));
        int cx=1150;
        float alpha=opacity*(full?1f:.91f);
        // A diagonal ink edge opens onto the face. The lower half of the
        // arena remains visible for jumping and dodging incoming attacks.
        float span=w/zoom.X;
        Bar(At(left,middle),span+4,(2*halfHeight+13)/zoom.Y,0,new Color(2,3,15)*alpha);
        Bar(At(left,middle),span,(2*halfHeight+2)/zoom.Y,0,new Color(9,10,45)*alpha);
        float speed=time*1.8f;
        for(int i=0;i<(full?67:20);i++)
        {
            float s=i%2==0?1:-1;
            float z=Frac(speed+Noise(i+333));
            float y=middle+halfHeight*(Noise(i+3344)-.5f)*1.88f;
            float x=left+s*(.13f+.45f*z)*w;
            Line(At(x,y),At(x+s*w*(.07f+.13f*z),y-9*z),(.6f+Noise(i)*2.3f)/zoom.Y,
                (i%4==0?Aqua:Blue)*(alpha*.62f*(1-z)));
        }
        var rect=new Rectangle(cx-369,cy-height,738,2*height);
        Vector2 scale=new Vector2(magnify)/zoom;
        var mid=At(left,middle);
        Main.spriteBatch.Draw(portrait,mid,rect,Color.White*alpha,0,new Vector2(369,height),scale,SpriteEffects.None,0);
        float edge=369*magnify;
        for (int side=-1;side<=1;side+=2)
        {
            var col=side==1?Blue:Aqua;
            for (int i=0;i<13;i++)
            {
                float x=left+side*(edge-5*i);
                Bar(At(x,middle),7f/zoom.X,2*halfHeight/zoom.Y,0f,new Color(5,7,32)*(alpha*(1-i/13f)));
            }
            float y=middle+side*halfHeight;
            Line(At(0,y),At(w,y),1.5f/zoom.Y,col*alpha);
            Line(At(left-side*w*.42f,y+side*5),At(left+side*w*.35f,y+side*5),.8f/zoom.Y,Blue*(alpha*.82f));
            Patch(Glow,At(left+side*(.31f-.24f*focus)*w,y),w*.32f/zoom.X,6/zoom.Y,Aqua*(.83f*alpha));
            for(int i=0;i<16;i++)
            {
                float u=Frac(Noise(i*4)+time*.82f);
                var b=At(left+side*w*(.24f+.28f*u),middle+(Noise(i+23)-.5f)*halfHeight*1.8f);
                Star(b,(1.2f+Noise(i)*2.87f)/zoom.X,IceTone(i)*(.74f*alpha*MathF.Sin(u*MathF.PI)));
            }
        }
        Color IceTone(int i)=>i%3==0?Pearl:Aqua;
        float glow=(.25f+.67f*focus+.23f*release)*alpha*(full?1:.59f);
        for (int s=-1;s<=1;s+=2)
        {
            Vector2 center=mid+new Vector2(s<0?-76:78,180-cy)*scale;
            Patch(Glow,center,79*scale.X,42*scale.Y,Blue*(glow*.78f));
            Patch(Glow,center,32*scale.X,16*scale.Y,Aqua*(glow*.67f));
            Patch(Glow,center,(39+176*focus)*scale.X,2.8f*scale.Y,Pearl*glow);
            Star(center,scale.X*(4+9*focus),Pearl*glow);
        }
        Vector2 tip=mid+new Vector2(-13,214-cy)*scale;
        Patch(Glow,tip,36*scale.X,34*scale.Y,Aqua*(glow*.48f));
        Star(tip,6*scale.X*glow,Pearl*glow);
    }
}
