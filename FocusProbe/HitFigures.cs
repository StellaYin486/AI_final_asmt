using System;
using System.Collections.Generic;
using System.Globalization;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;
using Terraria.GameContent;
using ReLogic.Graphics;

namespace FocusProbe;

// A number belongs to a specific practice dummy and one opt-in strike. Preserve
// Terraria's post-defence value, including crits, even when the HP is lower.
public sealed partial class FocusSystem
{
    private readonly List<Figure> figures=new(14);
    private NPC inspected;
    private int measuredHit;
    public int PeakStrike {get;private set;}
    public int JoinedPulses {get;private set;}
    internal enum Tone { Ordinary, Heavy, Blue, Red, Violet, Heart, Black }
    private readonly record struct Figure(NPC Who,Vector2 Where,Tone Style,int Value,int Start,int Last,string Text);
    private void InspectHit(ref NPC.HitInfo result) {measuredHit=result.Damage;}
    internal void MeasureDummyHit(NPC n,ref NPC.HitModifiers m)
    {
        if (!ReferenceEquals(n,inspected))return;
        m.ModifyHitInfo+=InspectHit;
        m.HideCombatText();
    }
    private void RecordNumber(NPC n,int amount,Tone style)
    {
        PeakStrike=Math.Max(PeakStrike,amount);
        Vector2 at=n.Center;
        int begin=battleFrame;
        // Blue can hit five times per second. One rolling number per body
        // communicates the actual accumulated pressure without hiding the orb.
        if (style==Tone.Blue)
            for (int i=figures.Count-1;i>=0;i--)
            {
                var p=figures[i];
                if(p.Style!=style || p.Who!=n || battleFrame-p.Last>17) continue;
                amount+=p.Value;
                begin=p.Start;
                figures.RemoveAt(i);
                JoinedPulses++;
                break;
            }
        if(figures.Count>=14) figures.RemoveAt(0);
        figures.Add(new(n,at,style,amount,begin,battleFrame,amount.ToString("N0",CultureInfo.InvariantCulture)));
    }

    private void DrawFigures()
    {
        if((!NearRoof && !DuelActive) || figures.Count==0)return;
        for(int i=0;i<figures.Count;i++)
        {
            var h=figures[i];
            int t=battleFrame-h.Last;
            bool blue=h.Style==Tone.Blue,core=h.Style==Tone.Heart;
            if(t>=(core?54:34))continue;
            if (core && t<3)continue;
            float age=core?t-3:t;
            float pop=1-Ease01((age-1)/7f);
            float a=1-Ease01((age-(core?32:18))/(core?19:16));
            float travel=blue?0:Ease01(age/(core?39:31));
            Vector2 origin=h.Where;
            if (blue && IsCaught(h.Who))origin=h.Who.Center;
            float raise=core?103+45*travel:blue?65:h.Style is Tone.Red or Tone.Black?68+37*travel:43+39*travel;
            var at=origin-Main.screenPosition-new Vector2(0,raise);
            if(blue && IsLaneDummy(h.Who))at.X+=(Array.IndexOf(lane,h.Who)-1)*14;
            var rgb=h.Style switch{
                Tone.Red=>new Color(255,158,101),Tone.Violet=>new Color(231,167,255),
                Tone.Heart=>new Color(241,213,255),Tone.Blue=>new Color(104,231,255),
                Tone.Black=>new Color(255,90,111),Tone.Heavy=>new Color(255,198,70),
                _=>new Color(244,231,199)
            };
            var font=FontAssets.CombatText[core?1:0].Value;
            Vector2 size=font.MeasureString(h.Text);
            float zoom=core?1.23f+.37f*pop:blue?.83f+.095f*pop:h.Style==Tone.Ordinary?.85f+.19f*pop:.99f+.2f*pop;
            float half=size.X*zoom*.5f;
            var screen=new Vector2(Main.screenWidth,Main.screenHeight);
            var bounds=screen*.5f/Main.GameViewMatrix.Zoom;
            if (Math.Abs(at.X-screen.X*.5f)>bounds.X+96 || Math.Abs(at.Y-screen.Y*.5f)>bounds.Y+130)continue;
            float left=screen.X*.5f-bounds.X+half+8;
            at.X=Math.Clamp(at.X,left,MathF.Max(left,screen.X-left));
            float safe=screen.Y*.5f-bounds.Y+MathF.Min(91,91/Main.GameViewMatrix.Zoom.Y);
            at.Y=MathF.Max(at.Y,MathF.Min(safe,h.Where.Y-Main.screenPosition.Y+56));
            if(core)
            {
                float w=half*(1.23f+.32f*pop);
                ForceVfx.Glare(at,w*1.92f,40,new Color(21,4,49)*a);
                ForceVfx.Glare(at,w*1.83f,23,new Color(157,31,238,0)*(.65f*a));
                foreach(float dir in Signs)
                {
                    var edge=at+new Vector2(dir*(half+10),0);
                    Rod(edge,edge+new Vector2((23+24*pop)*dir,-1*dir),1.2f,new Color(231,175,255,0)*a);
                    Rod(edge-new Vector2(4,-5),edge+new Vector2(4,-5),2,new Color(206,125,255,0)*a);
                }
            }
            at=new Vector2(MathF.Round(at.X),MathF.Round(at.Y));
            var dark=(core?new Color(53,5,88):new Color(13,7,34))*a;
            foreach(var o in Cardinal)
                Main.spriteBatch.DrawString(font,h.Text,at+o*(core?2:1.5f),dark,0,size*.5f,zoom,SpriteEffects.None,0);
            Main.spriteBatch.DrawString(font,h.Text,at,Color.Lerp(rgb,Color.White,pop*.83f)*a,0,size*.5f,zoom,SpriteEffects.None,0);
        }
    }
    private static readonly float[] Signs={-1f,1f};
}
