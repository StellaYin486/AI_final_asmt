using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;

namespace FocusProbe;

// All world-layer positions have already had Main.screenPosition removed.
// Rendering reads the simulation tick only, so pausing and frame skips never
// generate extra particles, consume gameplay RNG or advance an attack.
internal static partial class MeleeVisuals
{
    private static readonly Color Ink = new(7, 3, 14);
    private static readonly Color Red = new(250, 12, 45);
    private static readonly Color Ember = new(255, 26, 38, 0);
    private static readonly Color Hot = new(255, 182, 153);
    private static readonly Color Gold = new(255, 177, 61, 0);
    private static readonly Color Blue = new(14, 88, 255, 0);
    private static readonly Color Cyan = new(93, 230, 255, 0);
    private static readonly Color Ice = new(197, 250, 255);
    private static readonly Rectangle Halo = new(0, 0, 128, 128);
    private static readonly Rectangle Spike = new(128, 0, 128, 128);
    private static readonly Rectangle Ring = new(0, 128, 128, 128);
    private static readonly Rectangle Orb = new(128, 128, 128, 128);
    private static readonly Rectangle Pixel = new(64, 64, 1, 1);
    private const int Width = 768, Height = 512;
    private static Texture2D atlas;

    private static float Sat(float a) => Math.Clamp(a, 0f, 1f);
    private static float Ease(float a)
    {
        a = Sat(a);
        return a * a * (3f - 2f * a);
    }
    private static Vector2 Ray(float angle) => new(MathF.Cos(angle), MathF.Sin(angle));
    private static Vector2 Normal(Vector2 d) => new(-d.Y, d.X);
    private static float Noise(int seed)
    {
        uint x = unchecked((uint)seed * 747796405u + 2891336453u);
        x = unchecked(((x >> (int)((x >> 28) + 4)) ^ x) * 277803737u);
        return ((x >> 22) ^ x) / 4294967296f;
    }

    private static void EnsureAtlas()
    {
        if (atlas != null && !atlas.IsDisposed) return;
        Color[] data = new Color[Width * Height];
        for (int y = 0; y < 128; ++y)
            for (int x = 0; x < 128; ++x)
            {
                int i = x + Width * y;
                float u = x - 63.5f, v = y - 63.5f, r = MathF.Sqrt(u * u + v * v);
                float fall = Sat(1.001f - r * r / 3600f);
                data[i] = Color.White * (fall * fall * fall);
                float q = Sat((x - 4f) / 119f);
                float w = MathF.Min(6f * q, 1.2f * (1f - q));
                data[i + 128] = Color.White * Sat(w * 56f - MathF.Abs(v + 8 * w));
                data[i + Width * 128] = Color.White * Sat(1.9f - MathF.Abs(59f - r));
                if (r >= 60f) continue;
                float a = MathF.Atan2(v, u), z = r / 60f;
                float twist = a * 3f + z * 8f + .64f * MathF.Sin(a * 5f + z * 11f);
                float filament = MathF.Pow(.5f + .5f * MathF.Cos(twist), 7f);
                Color water = Color.Lerp(new Color(4, 11, 76), new Color(7, 71, 222), 1f - z);
                data[i + 128 + Width * 128] = Color.Lerp(water, Ice, filament * Sat(2.4f - z * 2.3f));
            }
        PaintCutIn(data);
        atlas = new Texture2D(Main.instance.GraphicsDevice, Width, Height);
        atlas.SetData(data);
    }

    internal static void Unload()
    {
        var old = atlas;
        atlas = null;
        if (old != null) Main.QueueMainThreadAction(old.Dispose);
    }

    private static void Patch(Rectangle cell, Vector2 p, float a, float rx, float ry, Color tint)
    {
        if (rx <= 0 || ry <= 0) return;
        Main.spriteBatch.Draw(atlas, p, cell, tint, a, new Vector2(64),
            new Vector2(rx, ry) / (cell == Ring ? 59f : 60f), SpriteEffects.None, 0f);
    }

    private static void Cut(Vector2 p, float a, float length, float width, Color tint)
    {
        if (length <= 0 || width <= 0) return;
        Main.spriteBatch.Draw(atlas, p, Spike, tint, a, new Vector2(5, 64),
            new Vector2(length / 118f, width / 108f), SpriteEffects.None, 0f);
    }

    private static void Line(Vector2 p, Vector2 q, float width, Color color)
    {
        if (width <= 0) return;
        Vector2 d = q - p;
        Main.spriteBatch.Draw(atlas, (p + q) * .5f, Pixel, color, d.ToRotation(),
            new Vector2(.5f), new Vector2(d.Length() + width * .55f, width), SpriteEffects.None, 0f);
    }

    internal static void Strike(Vector2 center, int dir, int step, int age)
    {
        if (age < 0 || age >= (step == 4 ? 23 : 13)) return;
        EnsureAtlas();
        if (step == 4)
        {
            float q = age / 23f, fade = 1f - q, r = 8f + 62f * (1f - fade * fade * fade);
            Patch(Halo, center, 0, 135, 85, Blue * fade);
            Patch(Halo, center, 0, 72 * fade, 63 * fade, Cyan * fade);
            Patch(Ring, center, 0, r, r, Ice * fade);
            Patch(Ring, center, 0, r + 5, r + 5, Blue * fade);
            for (int i = 0; i < 52; i++)
            {
                float theta = i * 2.39996f;
                Vector2 p = center + Ray(theta) * (r * (.29f + .8f * Noise(i)));
                Cut(p, theta, fade * (10 + Noise(101 + i) * 38), fade * (1 + Noise(20 + i) * 7),
                    (i % 3 == 0 ? Cyan : i % 3 == 1 ? Ice : Blue) * fade);
            }
            Patch(Halo, center, 0, 124 * fade, 5, Cyan * fade);
            return;
        }
        float power = step == 3 ? 1.45f : 1f;
        float k = 1f - Ease((age - (step == 3 ? 5f : 3f)) / 8f);
        float axis = (dir < 0 ? MathF.PI : 0f) - dir * (step == 3 ? .37f : .07f);
        Patch(Halo, center, axis, 40 * power, 23 * power, Gold * k);
        for (int j = 0; j < 15; j++)
        {
            float b = axis + (Noise(150 + j + 31 * step) - .5f) * 2.66f;
            float len = (8f + Noise(91 + j) * 24f) * power;
            Vector2 p = center + Ray(b) * (age * .13f * len);
            Cut(p, b, len * k, 4.7f * k, Ink * (.8f * k));
            Cut(p, b, len * k, 3.2f * k, (j % 3 == 0 ? Hot : Color.White) * k);
        }
        for (int s = -1; s <= 1; s += 2)
        {
            Cut(center, axis + 1.3f * s, 25 * power * k, 4.2f * k, Color.White * k);
            Cut(center + Ray(axis + MathHelper.PiOver2) * (4 * s), axis + MathF.PI, 36 * power * k, 2 * k, Gold * k);
        }
        Patch(Halo, center, 0, 10, 10, Color.White * k);
    }

    internal static void Charge(Vector2 hand, int dir, int age)
    {
        if (age < 0 || age >= 45) return;
        EnsureAtlas();
        float growth = Ease((age + 1) / 30f), squeeze = Ease((age - 41) / 3f);
        float r = 21f * growth * (1f - .38f * squeeze);
        Vector2 center = hand + Vector2.UnitX * dir * (2 + r);
        if (age >= 30) center += Ray(age * 2.64f) * .97f;
        Patch(Halo, center, 0, 2.55f * r, 2.55f * r, Blue);
        Patch(Orb, center, age * .16f * dir, r, r, Color.White);
        for (int i = 0; i < 14; i++)
        {
            float a = age * (.07f + Noise(i) * .11f) * dir + i * 2.4f;
            float radius = (.27f + .42f * Noise(i + 51)) * r;
            Vector2 p = center + Ray(a) * radius;
            Cut(p, a + MathHelper.PiOver2, r * .58f, 2.4f * growth, i % 3 > 0 ? Cyan : Ice);
            Cut(center + Ray(-a) * r * (1.17f + Noise(i + 80) * .53f), MathF.PI - a, r * .36f, 1.2f, Ice * growth);
        }
        Patch(Ring, center, 0, r, r, Ice);
        Patch(Ring, center, 0, r + 1, r + 1, Cyan * growth);
        Patch(Halo, center, 0, r, r, Ice * squeeze);
    }

    internal static void Beat(Vector2 center, float fraction, bool live, string label)
    {
        EnsureAtlas();
        Vector2 p = new(MathF.Round(center.X), MathF.Round(center.Y) - 49);
        float width = 54 * Sat(fraction);
        var batch = Main.spriteBatch;
        int x = (int)p.X, y = (int)p.Y;
        void Box(int left, int top, int w, int h, Color tint)
        {
            if (w > 0) batch.Draw(atlas, new Rectangle(left, top, w, h), Pixel, tint);
        }
        Box(x - 29, y - 3, 58, 6, Ink * .9f);
        Box(x - 27, y - 1, (int)MathF.Round(width), 2, live ? Ice : new Color(242, 220, 165));
        if (!live) return;
        Box(x - 30, y - 29, 60, 25, new Color(6, 24, 61));
        Box(x - 30, y - 29, 60, 2, new Color(62, 210, 255));
        Utils.DrawBorderString(batch, label, p - new Vector2(0, 26), Ice, .85f, .5f);
    }

    internal static void Cue(Vector2 center, float fraction, int number)
    {
        EnsureAtlas();
        float t = Sat(fraction), k = .64f + .36f * MathF.Sin(MathF.PI * t);
        Patch(Halo, center, 0, 42, 48, new Color(7, 21, 72) * .80f);
        Patch(Halo, center, 0, 30, 42, Blue * k);
        Patch(Halo, center - Vector2.UnitY * 7, 0, 51, 4, Cyan * k);
        for (int i = 0; i < 18; i++)
        {
            float side = i % 2 == 0 ? -1f : 1f;
            Vector2 p = center + new Vector2(side * (8 + Noise(i + 10) * 9), 21 - (30 * Noise(i + 12) + t * 26f) % 38f);
            Cut(p, -1.5f, 5f + 13f * Noise(53 + i), 2, (i % 3 == 0 ? Blue : Ice) * k);
        }
        if (!FocusSystem.MeleeHintsEnabled) return;
        for (int side = -1; side <= 1; side += 2)
        {
            Vector2 point = center + new Vector2(side * (21f + 9f * (1f - t)), -3);
            for (int dy = -1; dy <= 1; dy += 2)
            {
                Vector2 tail = point + new Vector2(side * 9, dy * 11);
                Line(point, tail, 6f, new Color(5, 26, 77));
                Line(point, tail, 4f, new Color(0, 148, 255));
                Line(point, tail, 1.8f, Color.White);
            }
        }
        // Each facet counts the next available hit.
        for (int j = 0; j < number; ++j)
        {
            Vector2 p = center + new Vector2((j - .5f * (number - 1)) * 7f, -29);
            Cut(p, -MathHelper.PiOver2, 6, 5, Ink);
            Cut(p, -MathHelper.PiOver2, 5, 3.4f, Ice);
        }
    }

    internal static void Mark(Vector2 center, float closing)
    {
        EnsureAtlas();
        float k = Sat(closing), radius = 11.5f - k * 3;
        Patch(Halo, center, 0, 23, 23, Ember * .76f);
        for (int j = 0; j < 4; ++j)
        {
            float angle = j * MathHelper.PiOver2 + k * .69f;
            Vector2 d = Ray(angle);
            for (int layer = 0; layer < 3; layer++)
            {
                float w = layer == 0 ? 4.6f : layer == 1 ? 2.6f : .8f;
                Color color = layer == 0 ? Red : layer == 1 ? Ink : Hot;
                Line(center + d * (radius - 4), center + d * (radius + 5), w, color);
                Vector2 last = center + Ray(angle + .28f) * radius;
                for (int i = 1; i <= 4; i++)
                {
                    Vector2 next = center + Ray(angle + .28f + i * .25f) * radius;
                    Line(last, next, w, color);
                    last = next;
                }
            }
        }
        Patch(Halo, center, 0, 3, 3, Red);
    }

    internal static void Echo(Vector2 center, int dir, int age)
    {
        if (age < 0 || age >= 5) return;
        EnsureAtlas();
        float fade = .68f * (1f - Ease((age - 1f) / 4f));
        Vector2 At(int x, int y) => center + new Vector2(x * dir, y);
        for (int j = 0; j < 9; j++)
        {
            Vector2 from = At(j % 5, j * 4 - 14);
            Cut(from, dir > 0 ? MathF.PI : 0f, (19 + 35 * Noise(j)) * (.8f + age * .11f), 1.2f, Ember * fade);
        }
        for (int layer = 0; layer < 2; ++layer)
        {
            float edge = layer == 0 ? 2 : 0;
            Color col = (layer == 0 ? Red : Ink) * fade;
            Line(At(5,-13), At(6,-9), 8 + edge, col);
            Line(At(3,-7), At(-2,4), 10 + edge, col);
            Line(At(4,-5), At(10,0), 4 + edge, col);
            Line(At(10,0), At(14,-7), 4 + edge, col);
            Line(At(0,-4), At(-11,1), 4 + edge, col);
            Line(At(-2,5), At(7,8), 5 + edge, col);
            Line(At(7,8), At(6,18), 4 + edge, col);
            Line(At(-3,5), At(-10,13), 5 + edge, col);
            Line(At(-10,13), At(-19,15), 4 + edge, col);
        }
    }

    private static void Filament(Vector2 a, Vector2 b, float width, float energy)
    {
        Line(a, b, width * 2.6f, Ember * (.48f * energy));
        Line(a, b, width * 1.69f, Red * energy);
        Vector2 rim = Normal(b - a).SafeNormalize(Vector2.UnitX) * (width * .64f);
        Line(a + rim, b + rim, width * .12f, Hot * energy);
        Line(a, b, width, Ink * energy);
    }

    // Kinks double back on themselves as the discharge forks. This path is
    // also used to crawl along the armor during the fourth-hit close-up.
    private static void Arc(Vector2 start, float angle, float length, float width,
        int seed, int age, float progress, float fade)
    {
        ReadOnlySpan<float> along = [0, .15f, .28f, .25f, .49f, .57f, .46f, .55f, .77f, .85f, 1f];
        ReadOnlySpan<float> turn = [0, -.06f, .037f, .13f, .07f, -.08f, -.11f, .01f, .1f, .024f, .04f];
        Vector2 d = Ray(angle), n = Normal(d) * (seed % 2 == 0 ? 1f : -1f);
        float tip = Sat(progress) * (along.Length - 1);
        Vector2 prev = start;
        for (int j = 1; j <= tip + 1 && j < along.Length; j++)
        {
            float part = Sat(tip - j + 1);
            if (part <= 0f) break;
            float twist = turn[j] + .047f * MathF.Sin(age * .53f + seed + j * 3.7f)
                + (Noise(seed + j * 37) - .5f) * .096f;
            Vector2 to = Vector2.Lerp(prev, start + length * (along[j] * d + n * twist), part);
            float w = width * (.36f + Noise(seed + j * 7) * .73f) * (1.09f - .075f * j);
            Filament(prev, to, w, fade);
            if ((j == 4 || j == 8) && part >= 1f)
            {
                float sign = j == 4 ? 1f : -1f;
                Vector2 a = to + length * (.067f * d + .105f * n * sign);
                Vector2 b = a + length * (-.047f * d + .032f * n * sign);
                Filament(to, a, w * .56f, fade);
                Filament(a, b, w * .36f, fade);
                float fork = (d + n * sign * .94f).ToRotation();
                Cut(b, fork, length * .21f, w * .7f, Red * fade);
                Cut(b, fork, length * .19f, w * .35f, Ink * fade);
            }
            prev = to;
        }
    }

    internal static void Flash(Vector2 center, int dir, int number, int age)
    {
        if (age < 0 || age >= 26) return;
        EnsureAtlas();
        if (number == 6) { Ground(center, age); return; }
        bool trail = number == 5, heavy = number == 4;
        float axis = dir < 0 ? MathF.PI : 0f;
        axis += dir * (heavy ? .85f : trail ? .38f : number == 2 ? .18f : number == 3 ? -.19f : -.04f);
        if (age < 2 && number < 4)
        {
            Patch(Halo, center, axis, 123, 79, Ink * .84f);
            Patch(Halo, center, axis, 66, 34, Hot * .65f);
            for (int j = 0; j < 22; j++)
                Cut(center, Noise(j) * MathF.Tau, 12 + Noise(j + 63) * 47, 4f, Ink);
            for (int i = 0; i < 2; i++)
            {
                Cut(center, axis + i * MathF.PI, 109, 4f, Red);
                Cut(center, axis + i * MathF.PI, 78, 1.1f, Color.White);
            }
            return;
        }
        float power = heavy ? 1.65f : trail ? .59f : 1f;
        float fade = 1f - Ease((age - (trail ? 4f : 9f)) / (trail ? 13f : 16f));
        if (fade <= 0) return;
        float reach = .22f + .78f * Ease((age + (number > 3 ? 2 : -1)) / 4f);
        // In the side view the character is only 26 px behind the fist.
        // Put the dense part of the halo over the target, leaving the head,
        // planted foot and shoulder visible throughout the nine-tick hold.
        bool punch = number < 4;
        Vector2 glow = punch ? center + Ray(axis) * 14f : center;
        Patch(Halo, glow, axis, power * (punch ? 137 : 168), power * 104, Ink * (.77f * fade));
        Patch(Halo, glow, axis, power * (punch ? 90 : 113), power * 69, Ember * fade);
        for (int j = 0; j < (trail ? 5 : 10); ++j)
        {
            float angle = axis + (j < 4 ? (j - 1.5f) * .56f : j * 2.4f)
                + .105f * MathF.Sin(age * .49f + 43 * j + number);
            int seed = 181 * number + 93 * j;
            float length = power * reach * (61f + Noise(seed) * 64f);
            float width = power * (3.8f + Noise(seed + 22) * 4.8f) * (.48f + fade * .52f);
            if (punch && dir * MathF.Cos(angle) < -.06f)
            {
                // Route backward forks up and down without mirroring the
                // little bends that give each individual bolt its shape.
                float arc = (j == 4 ? 1.27f : j == 9 ? 1.05f : 1.58f)
                    + .045f * MathF.Sin(age * .48f + j);
                angle = (dir < 0 ? MathF.PI : 0f) + dir * (j == 4 || j == 7 ? arc : -arc);
                width *= .71f;
                length *= j == 7 ? 1.26f : .88f;
            }
            else if (j >= 4 && MathF.Cos(angle - axis) < -.65f) { width *= .46f; length *= .75f; }
            Vector2 p = center + Ray(angle) * (length * (1f - fade) * .52f);
            // Flat opposing facets under the bolt sell a fracture without a
            // GPU readback or binding a new render target in the HUD layer.
            Cut(p, angle - .085f, length * 1.46f, width * 3.8f, Ink * (fade * .52f));
            Cut(p, angle - .07f, length * 1.31f, width * .26f, Hot * fade);
            Arc(p, angle, length, width, seed, age, reach, fade);
        }
        for (int i = 0; i < (trail ? 17 : 54); i++)
        {
            float angle = axis + (Noise(i + 79) - .5f) * (i % 5 == 0 ? MathF.Tau : 2.47f);
            if (punch && dir * MathF.Cos(angle) < -.22f) continue;
            Vector2 p = center + Ray(angle) * (power * Noise(i + 187) * (11 + age * 8));
            Cut(p, angle, power * (5 + 30 * Noise(i + 53)) * fade, power * (1 + 5 * Noise(i + 418)),
                (i % 6 == 0 ? Hot : i % 3 == 0 ? Red : Ink) * fade);
        }
        Patch(Halo, center, axis, 17 * power, 13 * power, Ember * fade);
        Patch(Halo, center, axis, 58 * power * fade, 2f, Hot * fade);
        Cut(center, axis - 1.22f, 23 * power, 3f, Color.White * fade);
    }

    private static void Ground(Vector2 center, int age)
    {
        float k = 1f - Ease((age - 7) / 18f), u = Ease((age + 1f) / 9f);
        Patch(Halo, center, 0, 186f, 39, Ember * k);
        for (int side = -1; side <= 1; side += 2)
        {
            float axis = side > 0 ? 0f : MathF.PI;
            Arc(center, axis, 138, 6, 54 + side, age, u, k);
            Cut(center, axis, u * 161f, 4 * k, Hot * k);
            for (int i = 0; i < 16; i++)
            {
                int id = 179 * side + i;
                float t = Sat(age / (12f + 13f * Noise(id)));
                float height = t * (1 - t) * 4f * (13 + Noise(16 + id) * 59);
                Vector2 p = center + new Vector2(side * (11 + 116 * Noise(id + 49)) * t, -height);
                Cut(p, axis + t * 5f, 14 * k, 6, Ink * k);
                Cut(p, axis + t * 5f, 12 * k, 2, Red * k);
                Cut(center + new Vector2(side * i * 6f * u, 0), axis - .67f * side,
                    k * (8 + 36 * Noise(id + 39)), 12 * k, Ink * k);
            }
        }
    }
}
