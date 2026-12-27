using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;

namespace FocusProbe;

internal static partial class MeleeVisuals
{
    // Top row of the atlas holds the gloved fist, bottom row the armor.
    // Cache the facets once and flex the armor in vertical strips on impact.
    private static readonly Rectangle Glove = new(256, 0, 256, 256);

    private static void PaintCutIn(Color[] data)
    {
        int x0 = 384, y0 = 248;
        void Fill(Color tint, params (int x, int y)[] path)
        {
            Span<float> edges = stackalloc float[path.Length];
            int top = y0 == 248 ? 0 : 256, bottom = top + 256;
            for (int row = top; row < bottom; row++)
            {
                int count = 0;
                float y = row - y0 + .5f;
                for (int i = 0; i < path.Length; i++)
                {
                    var a = path[i];
                    var b = path[(i + 1) % path.Length];
                    if ((a.y > y) == (b.y > y)) continue;
                    edges[count++] = x0 + a.x + (y - a.y) * (b.x - a.x) / (b.y - a.y);
                }
                edges[..count].Sort();
                for (int i = 1; i < count; i += 2)
                {
                    int l = Math.Max(top == 0 ? Glove.Left : 0, (int)MathF.Round(edges[i - 1]));
                    int r = Math.Min(top == 0 ? Glove.Right : Width, (int)MathF.Round(edges[i]));
                    for (int x = l; x < r; x++) data[x + row * Width] = tint;
                }
            }
        }
        Color dark = new(13, 18, 38), mid = new(55, 77, 112), pale = new(122, 162, 194);
        Color light = new(205, 232, 242), bronze = new(254, 178, 80);
        Fill(Ink, (-108,-268),(3,-268),(44,-82),(-57,-66));
        for (int j = 0; j < 8; j++)
        {
            int y = -257 + 24*j, x = -103 + 6*j;
            Fill(Ink,(x,y),(x+102,y-24),(x+111,y-4),(x+7,y+25));
            Fill(mid,(x+3,y+2),(x+100,y-20),(x+107,y-6),(x+9,y+21));
            Fill(pale,(x+4,y+2),(x+69,y-12),(x+35,y+13),(x+9,y+21));
            Fill(light,(x+5,y+3),(x+80,y-15),(x+11,y+10));
        }
        Fill(Ink,(-80,-25),(-85,-69),(-58,-110),(25,-131),(76,-102),(86,-51),(46,-7));
        Fill(mid,(-76,-59),(-55,-106),(24,-124),(69,-99),(71,-53),(27,-26));
        Fill(pale,(-76,-63),(-55,-106),(24,-124),(55,-103),(3,-87),(-35,-56));
        Fill(light,(-72,-73),(-55,-106),(23,-124),(-47,-96));
        Fill(dark,(-61,-71),(-45,-89),(9,-107),(-38,-85));
        for (int i = 0; i < 4; i++)
        {
            int x = i*34-77, y = i == 0 || i == 3 ? -7 : -1;
            Fill(Ink,(x,y-13),(x-2,y-47),(x+7,y-57),(x+30,y-61),(x+36,y-39),(x+36,y-12),(x+28,y+2),(x+6,y+2));
            Fill(mid,(x+3,y-13),(x+2,y-44),(x+9,y-54),(x+26,y-57),(x+32,y-40),(x+32,y-13),(x+27,y-2),(x+8,y-2));
            Fill(pale,(x+3,y-27),(x+2,y-44),(x+10,y-54),(x+25,y-57),(x+27,y-40),(x+13,y-19));
            Fill(light,(x+4,y-39),(x+10,y-53),(x+25,y-57),(x+13,y-43));
            Fill(dark,(x+4,y-13),(x+31,y-22),(x+27,y-17),(x+11,y-12));
            Fill(Hot,(x+8,y-4),(x+28,y-7),(x+31,y-14),(x+28,y-2),(x+10,y-1));
        }
        Fill(Ink,(69,-24),(21,-35),(7,-58),(19,-80),(57,-107),(78,-96),(90,-47));
        Fill(mid,(68,-31),(24,-40),(13,-57),(21,-76),(58,-101),(73,-91),(85,-49));
        Fill(pale,(18,-56),(22,-76),(56,-100),(70,-88),(49,-65),(30,-47));
        Fill(light,(22,-72),(56,-100),(42,-80));
        Fill(dark,(43,-61),(80,-55),(65,-48));
        Fill(Hot,(23,-39),(50,-36),(74,-42),(67,-31));

        y0 = 310;
        Fill(Ink,(-384,26),(-219,-30),(-91,-12),(-37,0),(37,0),(104,-14),(218,-24),(383,3),(383,202),(-384,202));
        Fill(pale,(-384,32),(-214,-25),(-99,-10),(-33,5),(51,4),(124,-13),(217,-19),(383,7),(383,16),(214,-11),(64,11),(-42,13),(-214,-17),(-384,40));
        Fill(mid,(-384,47),(-217,-14),(-38,18),(-71,202),(-384,202));
        Fill(pale,(-321,33),(-217,-14),(-111,9),(-210,2),(-290,95));
        Fill(dark,(9,18),(209,-6),(383,22),(383,202),(114,202));
        Fill(mid,(71,19),(205,-6),(362,20),(176,13),(108,90));
        Fill(bronze,(-81,111),(0,26),(81,111),(0,196));
        Fill(Ink,(-71,111),(0,35),(71,111),(0,185));
        Fill(bronze,(-18,100),(0,89),(18,100),(18,122),(0,132),(-18,122));
        for (int i = 0; i < 54; i++)
        {
            int x = (int)(Noise(i + 71) * 191 + 98) * (i%2 == 0 ? -1 : 1);
            int y = (int)(Noise(i + 93) * 132 + 19);
            Fill(Ink,(x,y),(x+13,y-8),(x+3,y));
        }
    }

    internal static void CutIn(int dir, int age)
    {
        if (age < 0 || age > 25) return;
        EnsureAtlas();
        float w = Main.screenWidth, h = Main.screenHeight;
        float t = age - 5, press = Ease(t / 6), push = age / 25f;
        float scale = MathF.Min(w / 530f, h / 256f) * (1f + .10f * push);
        float angle = dir * (-.41f + .067f * push);
        Vector2 origin = new(w * .5f, h * .48f);
        Vector2 right = Ray(angle) * dir, down = Normal(Ray(angle));
        Vector2 At(float x, float y) => origin + (right * x + down * y) * scale;
        SpriteEffects flip = dir < 0 ? SpriteEffects.FlipHorizontally : SpriteEffects.None;
        var batch = Main.spriteBatch;
        batch.Draw(atlas, new Rectangle(0, 0, (int)w, (int)h), Pixel, Ink);
        Patch(Halo, origin, angle, w * .68f, h * .64f, Ember * .48f);
        for (int j = 0; j < 90; j++)
        {
            float u = Noise(j + 17) * 1.8f - .9f;
            float v = ((Noise(j + 293) + age * .025f) % 1f) * 1.5f - .75f;
            Vector2 p = origin + u * w * right + v * h * down;
            Cut(p, angle - MathHelper.PiOver2, (22 + Noise(j + 2) * 131) * scale,
                (1 + 7 * Noise(j + 48)) * scale, (j%4 == 0 ? Red : Ink) * .62f);
        }
        float depth = 23f * press;
        for (int x = 0; x < Width; x += 6)
        {
            float offset = x + 3 - Width * .5f;
            float sag = depth * Ease((136 - MathF.Abs(offset)) / 85f);
            batch.Draw(atlas, At(offset, sag), new Rectangle(x, 256, 6, 256), Color.White, angle,
                new Vector2(3, 54), new Vector2(scale + .6f / 6f, scale), flip, 0f);
        }
        float approach = -105 * (1f - Ease(age / 5f));
        batch.Draw(atlas, At(0, depth + approach + 3), Glove, Color.White, angle,
            new Vector2(128, 248), new Vector2(scale * (1f + .06f * press), scale * (1f - .055f * press)), flip, 0f);
        if (t >= 0)
        {
            var point = At(0, depth);
            Patch(Halo, point, angle, 157 * scale, 48 * scale, Ember);
            for (int j = 0; j < 8; ++j)
            {
                float grow = Ease((t + 2 - j * 1.55f) / 11f);
                if (grow <= 0) continue;
                Vector2 root = At((j%2 == 0 ? 1 : -1) * (11 + Noise(j)*37), depth);
                float arc = j < 2 ? -.17f : j < 4 ? .57f : j < 6 ? 1.2f : -1.25f;
                Vector2 path = right * (MathF.Cos(arc) * (j%2 == 0 ? 1 : -1)) + down * MathF.Sin(arc);
                Arc(root, path.ToRotation(), (j < 4 ? 239 : 157) * scale,
                    (j < 4 ? 14 : 9) * scale, 41*j + 11, age, grow, 1f);
            }
            for (int j = 0; j < 49; j++)
            {
                float a = j * 2.39996f;
                float travel = (Noise(j) + t * .064f) % 1;
                var p = point + Ray(a) * travel * (96f + Noise(j + 294) * 62f) * scale;
                Cut(p, a, (1f - travel) * 18 * scale, 1.55f * scale, j%2 == 0 ? Hot : Ember);
            }
            Patch(Halo, point, angle, 122 * scale, 6 * scale, Hot);
            Patch(Halo, point, angle, 17 * scale, 10 * scale, Color.White);
        }
        int bar = (int)(h * (.048f + push * .021f));
        batch.Draw(atlas, new Rectangle(0, 0, (int)w, bar), Pixel, Ink);
        batch.Draw(atlas, new Rectangle(0, (int)h - bar, (int)w, bar), Pixel, Ink);
    }
}
