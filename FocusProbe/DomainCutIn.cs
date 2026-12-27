using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;

namespace FocusProbe;

internal static partial class DomainVisuals
{
    // Original close-up, drawn in local pixel coordinates. The illustration
    // is cached once. The glint, frame wipe and edge traces are live.
    private const int PanelWidth = 184, PanelHeight = 76;
    private static Texture2D cutIn;

    private static void UnloadCutIn()
    {
        Texture2D old = cutIn;
        cutIn = null;
        if (old != null) Main.QueueMainThreadAction(old.Dispose);
    }

    private static Texture2D MakeCutIn()
    {
        var pixels = new Color[PanelWidth * PanelHeight];
        Color rim = new(100, 232, 255), light = new(240, 254, 255);
        for (int y = 0; y < PanelHeight; ++y)
        {
            int inset = (PanelHeight - y) * 2 / 5;
            float band = MathF.Abs(y - 20) / 56f;
            float stripe = Noise(y + 855);
            for (int x = inset; x < inset + 153; ++x)
            {
                float k = Smooth(1f - MathF.Abs(x - 92f) / 77f);
                float ray = Smooth((stripe - .72f) * 4f) * Smooth((MathF.Abs(x - 91f) - 23f) / 56f);
                Color tone = Color.Lerp(new Color(9, 11, 41), new Color(34, 80, 171), k * (1f - band));
                tone = Color.Lerp(tone, rim, .60f * ray);
                if (x == inset || x == inset + 152 || y == 0 || y == PanelHeight - 1) tone = rim;
                else if (y == 2 || y == PanelHeight - 3) tone = new Color(64, 107, 226);
                pixels[x + y * PanelWidth] = tone;
            }
        }

        // Small, integer-aligned facets preserve the creases and nails at
        // ordinary game zoom. Negative space separates the crossed fingers.
        void Poly(Color paint, params (int x, int y)[] p)
        {
            Span<float> edges = stackalloc float[p.Length];
            for (int y = 0; y < PanelHeight - 1; ++y)
            {
                int count = 0;
                for (int i = 0; i < p.Length; ++i)
                {
                    var a = p[i];
                    var b = p[(i + 1) % p.Length];
                    if ((a.y > y) == (b.y > y)) continue;
                    edges[count++] = 56f + a.x + (y + .5f - a.y) * (b.x - a.x) / (b.y - a.y);
                }
                edges[..count].Sort();
                for (int j = 0; j + 1 < count; j += 2)
                    for (int x = (int)MathF.Round(edges[j]); x < (int)MathF.Round(edges[j + 1]); ++x)
                        pixels[x + y * PanelWidth] = paint;
            }
        }
        Color ink = new(11, 16, 45), shadow = new(84, 67, 120), mid = new(185, 126, 145);
        Color skin = new(250, 192, 165), lit = new(255, 226, 195);
        Color nail = new(255, 218, 213), reflected = new(155, 208, 251);

        // Wrist, palm and the long finger crossing behind the index.
        Poly(rim, (12,48),(17,39),(24,37),(31,22),(40,5),(45,3),(50,5),(51,11),
            (43,27),(53,39),(56,51),(52,64),(57,76),(19,76),(21,66),(12,58));
        Poly(ink, (13,49),(18,40),(25,38),(32,22),(41,6),(45,4),(49,6),(50,11),
            (42,27),(52,39),(55,51),(51,64),(56,76),(20,76),(22,66),(13,58));
        Poly(shadow, (18,43),(31,35),(46,30),(53,47),(49,63),(54,76),(22,76),(23,64),(15,56));
        Poly(mid, (20,44),(34,34),(43,29),(49,42),(46,57),(42,65),(46,75),(29,75),(29,65),(19,57));
        Poly(skin, (26,56),(42,41),(50,45),(40,61),(32,66));
        Poly(skin, (27,39),(35,23),(42,7),(46,5),(49,8),(48,12),(40,27),(37,39));
        Poly(reflected, (27,39),(34,22),(42,7),(45,5),(42,11),(36,24),(29,39));
        Poly(mid, (34,23),(43,17),(48,10),(40,27),(38,35),(30,37));
        Poly(ink, (37,18),(41,18),(44,20),(40,19));
        Poly(lit, (40,13),(44,6),(47,6),(49,9),(46,14),(43,15));
        Poly(light, (42,10),(45,6),(48,7),(44,8));

        // Index in the foreground, with a bright rim on the knuckle.
        Poly(rim, (45,39),(34,30),(22,16),(21,10),(25,7),(30,8),(40,19),(48,28),(53,41));
        Poly(ink, (45,39),(33,30),(22,16),(22,11),(25,8),(30,9),(39,19),(47,28),(52,41));
        Poly(mid, (44,39),(35,30),(24,16),(23,12),(26,9),(30,10),(39,21),(46,29),(51,44));
        Poly(skin, (46,36),(36,28),(25,15),(24,12),(27,10),(30,11),(38,21),(45,29),(49,39));
        Poly(lit, (25,11),(29,10),(37,20),(44,27),(47,34),(37,24));
        Poly(light, (25,11),(27,10),(31,12),(38,21),(36,20),(29,12));
        Poly(nail, (24,12),(26,11),(29,12),(32,16),(29,19),(25,15));
        Poly(shadow, (29,21),(31,18),(34,17),(32,19));
        Poly(shadow, (37,30),(39,27),(43,26),(40,28));
        Poly(mid, (41,36),(45,34),(44,37),(49,44));

        // Two tucked fingers and the thumb pressed across the palm.
        Poly(ink, (13,52),(13,45),(18,39),(22,39),(24,35),(29,33),(36,37),(39,47),
            (36,55),(31,56),(27,54),(24,59),(18,58));
        Poly(mid, (14,46),(18,41),(22,41),(27,50),(24,57),(19,57),(15,53));
        Poly(lit, (14,46),(18,41),(22,41),(23,44),(19,44),(17,49));
        Poly(skin, (17,47),(22,44),(25,49),(23,54),(19,53));
        Poly(nail, (19,48),(22,47),(24,50),(23,53),(20,53));
        Poly(mid, (23,39),(26,36),(29,35),(35,38),(37,46),(34,54),(30,54),(27,50));
        Poly(skin, (24,39),(27,36),(30,36),(34,39),(35,47),(30,50),(27,46));
        Poly(lit, (24,39),(28,35),(32,37),(34,41),(29,39),(26,43));
        Poly(nail, (29,43),(33,42),(35,47),(31,49),(29,48));
        Poly(ink, (25,54),(31,47),(37,44),(45,40),(50,41),(53,45),(52,51),(44,56),(34,60),(28,59));
        Poly(mid, (27,54),(32,48),(39,45),(46,41),(50,42),(52,46),(50,51),(42,55),(34,59),(29,58));
        Poly(skin, (28,54),(34,48),(46,42),(50,43),(50,48),(42,53),(33,57));
        Poly(lit, (28,54),(34,48),(46,42),(50,43),(42,46),(35,51));
        Poly(shadow, (35,49),(38,51),(38,55),(37,52));
        Poly(nail, (28,54),(32,50),(35,50),(36,54),(32,57),(29,56));
        Poly(lit, (46,56),(52,51),(49,59),(45,63),(43,63));
        Poly(ink, (23,62),(30,64),(35,67),(31,66),(26,65));
        Poly(ink, (19,71),(51,66),(54,65),(59,76),(18,76));
        Poly(reflected, (20,72),(53,66),(54,68),(21,74));
        Poly(shadow, (21,75),(54,68),(55,70),(30,75));

        Texture2D result = new(Main.instance.GraphicsDevice, PanelWidth, PanelHeight);
        result.SetData(pixels);
        return result;
    }

    private static void DrawCutIn(float seconds, float progress)
    {
        if (cutIn == null || cutIn.IsDisposed) cutIn = MakeCutIn();
        float enter = Smooth((seconds + .016f) / .15f);
        Vector2 screen = new(Main.screenWidth, Main.screenHeight);
        Vector2 zoom = Main.GameViewMatrix.Zoom;
        float scale = MathF.Min(3f, MathF.Min(screen.X * .39f / PanelWidth, screen.Y * .225f / PanelHeight));
        Vector2 pixels = new Vector2(scale) / zoom;
        Vector2 anchor = new Vector2(screen.X * (.77f + .16f * (1f - enter)), screen.Y * .222f);
        Vector2 center = screen * .5f + (anchor - screen * .5f) / zoom;
        Vector2 offset = new(PanelWidth * .5f, PanelHeight * .5f);
        Main.spriteBatch.Draw(cutIn, center, null, Color.White * enter, 0f, offset,
            pixels, SpriteEffects.None, 0f);
        Vector2 tip = center + (new Vector2(100, 5) - offset) * pixels;
        float px = pixels.X;
        float shine = enter * (.55f + .45f * progress);
        Patch(Glow, tip, 28f * px, 18f * px, Blue * (.69f * shine));
        Patch(Glow, tip, 13f * px, 12f * px, Aqua * (.78f * shine));
        Patch(Glow, tip, (14f + progress * 43f) * px, 1.7f * px, Pearl * shine);
        Star(tip, (4f + progress * 5f) * px, Pearl * shine);
        for (int i = 0; i < 14; i++)
        {
            float u = Frac(seconds * .82f + Noise(91 + i));
            float side = i % 2 == 0 ? 1f : -1f;
            Vector2 a = new Vector2(side * (28f + 38f * (1f - u)), 8f + 48f * Noise(532 + i));
            Vector2 b = a + new Vector2(side * (6f + Noise(55 + i) * 7f), 0f);
            Color bright = i % 3 == 0 ? Pearl : Aqua;
            Line(tip + a * pixels, tip + b * pixels, .52f * px, bright * (.7f * enter * MathF.Sin(u * MathF.PI)));
        }
    }
}
