using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;

namespace FocusProbe;

// Game-scale coordinates. The caller owns world positions, time and contacts.
// The only persistent state here is the atlas for the current graphics device.
internal static class BlueVisuals
{
    private const float Radius = 31.5f;
    private static readonly Color Sky = new(28, 106, 255, 0);
    private static readonly Color Frost = new(96, 211, 255, 0);
    private static readonly Color Ice = new(209, 255, 254, 0);
    private static readonly Rectangle Mantle = new(0, 0, 128, 128);
    private static readonly Rectangle Vapor = new(128, 0, 128, 128);
    private static readonly Rectangle Heart = new(0, 128, 128, 128);
    private static readonly Rectangle Glow = new(128, 128, 128, 128);
    private static readonly Rectangle Dot = new(192, 192, 1, 1);
    private static readonly Vector2 Pivot = new(64f, 64f);
    private static readonly Vector2 Half = new(.5f, .5f);
    private static Texture2D atlas;

    private static float Smooth(float t)
    {
        t = Math.Clamp(t, 0f, 1f);
        return t * t * (3f - 2f * t);
    }

    private static float Noise(int id)
    {
        uint n = unchecked((uint)id * 747796405u + 2891336453u);
        n = unchecked(((n >> (int)((n >> 28) + 4)) ^ n) * 277803737u);
        return ((n >> 22) ^ n) / 4294967296f;
    }

    private static float Frac(float t) => t - MathF.Floor(t);
    private static Vector2 Ray(float a) => new(MathF.Cos(a), MathF.Sin(a));

    // Precompute irregular, curling bands once. The two vapor passes rotate
    // separately so the rolling surface changes shape without updating pixels.
    private static void EnsureAtlas()
    {
        if (atlas != null && !atlas.IsDisposed) return;
        var pixels = new Color[256 * 256];
        for (int y = 0; y < 128; ++y)
        for (int x = 0; x < 128; ++x)
        {
            int i = x + 256 * y;
            float u = (x - 63.5f) / 51f, v = (y - 63.5f) / 51f;
            float r = MathF.Sqrt(u * u + v * v), a = MathF.Atan2(v, u);
            float wave = .064f * MathF.Sin(5f * a) + .038f * MathF.Cos(9f * a)
                + .032f * MathF.Cos(16f * a) + .018f * MathF.Sin(26f * a);
            float d = r / (1f + wave);
            Color sea = Color.Lerp(new Color(0, 117, 244), new Color(8, 20, 140), Smooth((d - .54f) / .44f));
            pixels[i] = sea * Smooth((1.04f - d) * 14f);

            float swirl = 7f * a + 17f * r + 2.1f * MathF.Sin(5f * a + 9f * r)
                + 1.4f * MathF.Cos(8f * a + 11f * r);
            float foam = Smooth(.57f + .59f * MathF.Cos(swirl));
            float wisp = Smooth((r - .3f) / .29f) * Smooth((1.07f + wave - r) / .18f);
            Color vapor = Color.Lerp(new Color(4, 43, 173), new Color(34, 219, 255), foam);
            pixels[i + 128] = vapor * (wisp * (.16f + .79f * foam));

            Color core = Color.Lerp(Color.White, new Color(177, 253, 255), Smooth((r - .16f) / .23f));
            core = Color.Lerp(core, new Color(21, 175, 255), Smooth((r - .39f) / .28f));
            pixels[i + 32768] = core * Smooth((.85f - r) / .37f);

            float g = Math.Clamp((1f - r * r) * 1.003f, 0f, 1f);
            pixels[i + 32896] = Color.White * (g * g * g);
        }
        atlas = new Texture2D(Main.instance.GraphicsDevice, 256, 256);
        atlas.SetData(pixels);
    }

    internal static void Unload()
    {
        Texture2D old = atlas;
        atlas = null;
        if (old != null) Main.QueueMainThreadAction(old.Dispose);
    }

    private static void Layer(Rectangle cell, Vector2 at, float rx, float ry, Color tint, float angle = 0f)
        => Main.spriteBatch.Draw(atlas, at, cell, tint, angle, Pivot,
            new Vector2(rx / 51f, ry / 51f), SpriteEffects.None, 0f);

    private static void Bar(Vector2 at, float w, float h, float angle, Color tint)
        => Main.spriteBatch.Draw(atlas, at, Dot, tint, angle, Half, new Vector2(w, h), SpriteEffects.None, 0f);

    private static void Line(Vector2 from, Vector2 to, float width, Color tint)
    {
        Vector2 d = to - from;
        Bar((from + to) * .5f, d.Length() + .7f, width, MathF.Atan2(d.Y, d.X), tint);
    }

    private static void Star(Vector2 center, float r, Color tint)
    {
        Layer(Glow, center, r, r, tint * .56f);
        Bar(center, r * 2f, 1.3f, 0f, tint);
        Bar(center, r * 1.35f, 1.15f, MathF.PI / 2f, tint);
    }

    internal static void Charge(Vector2 hand, float seconds)
    {
        EnsureAtlas();
        float t = MathF.Max(0f, seconds);
        float level = .24f + .76f * Smooth(t / .36f);
        Layer(Glow, hand, 28f, 24f, Sky * level);
        for (int i = 0; i < 28; ++i)
        {
            float q = Frac(Noise(i + 67) - t * (.85f + Noise(i + 64)));
            float a = MathF.Tau * Noise(i + 203) + q * 1.45f;
            float r = (5f + 25f * q) * level;
            Vector2 p = hand + Ray(a) * r;
            Line(p, hand + Ray(a + .084f) * (r + 4f), 1.25f, Frost * (level * (1f - q)));
            if (i % 6 == 0) Bar(p, 2.2f, 2.2f, a, Ice * (level * (1f - q)));
        }
        Layer(Glow, hand, 11f, 10f, Frost * level);
        Star(hand, (6.5f + MathF.Sin(t * 8f)) * level, Ice * level);
    }

    private static void Inflow(Vector2 center, float t, float scale)
    {
        // Fast streaks sink toward the center, with less spill below the ball.
        for (int i = 0; i < 66; ++i)
        {
            float p = Frac(t * (.5f + .45f * Noise(i + 61)) + Noise(7 * i + 22));
            float d = 26f + (1f - MathF.Pow(p, 1.7f)) * (44f + 44f * Noise(i + 992));
            Vector2 n = Ray(MathF.Tau * Noise(i + 332));
            n.Y *= n.Y > 0f ? .42f : .83f;
            n *= scale;
            Vector2 point = center + n * d;
            float light = MathF.Sin(p * MathF.PI) * scale;
            Line(point, point + n * (3f + 13f * p), .94f + Noise(i + 318) * .64f, Frost * (.84f * light));
            if (i % 9 == 0) Star(point, 2.9f * scale, Ice * light);
            else Bar(point, 1.55f, 1.55f, 0f, Ice * light);
        }
        // Cosmetic stone chips follow short lifting arcs. No tile queries or edits.
        for (int i = 0; i < 16; ++i)
        {
            float p = Frac(t * (.43f + .41f * Noise(i + 121)) + Noise(61 + i));
            float lift = MathF.Sin(p * MathF.PI);
            float x = (i % 2 == 0 ? 1f : -1f) * (46f + 64f * Noise(i + 4)) * (1f - MathF.Pow(p, 1.7f));
            float y = 32f * (1f - p) - lift * (10f + 17f * Noise(i + 44));
            Vector2 pos = center + new Vector2(x, y) * scale;
            float size = (2.4f + 4.3f * Noise(i * 4 + 9)) * scale;
            float angle = t * 2.75f + i * 1.77f;
            Bar(pos, size, .72f * size, angle, new Color(15, 29, 72) * lift);
            Bar(pos - Ray(angle + 1.57f) * (size * .29f), size, 1.1f, angle, Frost * lift);
        }
    }

    private static void Wake(Vector2 center, float t, float axis)
    {
        float speed = MathF.Abs(axis);
        if (speed < .01f) return;
        float back = axis < 0f ? 1f : -1f;
        Layer(Glow, center + Vector2.UnitX * (-axis * Radius), 80f * speed, Radius, Sky * (.62f * speed));
        for (int i = 0; i < 18; ++i)
        {
            float q = Frac(t * 1.55f + Noise(i + 500));
            float h = (Noise(i * 9) - .5f) * Radius * 1.64f;
            Vector2 from = center + new Vector2((20f + q * 61f * speed) * back, h);
            Vector2 to = from + new Vector2(back * (16f + 29f * Noise(i + 674)) * speed, h * .07f);
            Line(from, to, 3f, Sky * ((1f - q) * .6f * speed));
            Line(from, to, 1.12f, Frost * ((1f - q) * speed));
        }
    }

    private static void Electricity(Vector2 center, float t, float r, float opacity)
    {
        for (int i = 0; i < 7; ++i)
        {
            float phase = t * 2.42f + Noise(i + 41);
            int seed = (int)phase * 83 + i * 31;
            float light = opacity * (.13f + .87f * MathF.Sin(MathF.PI * Frac(phase)));
            float start = i * MathF.Tau / 7f + t * .47f + .35f * Noise(seed + 12);
            float length = .66f + .58f * Noise(seed + 43);
            Vector2 prev = center + Ray(start) * (.78f * r);
            for (int k = 1; k <= 11; ++k)
            {
                float u = k / 11f, a = start + length * u;
                float jag = .34f * (Noise(seed + 22 * k) - .5f) + .04f * MathF.Sin(t * 17f + k);
                Vector2 next = center + Ray(a) * (r * (.76f + .38f * MathF.Sin(u * MathF.PI) + jag));
                Line(prev, next, 3.7f, Sky * (.7f * light));
                Line(prev, next, 1.25f, Ice * light);
                if (k is 3 or 8)
                {
                    Vector2 fork = next + Ray(a + .72f) * (r * .14f);
                    Line(next, fork, 1.1f, Frost * light);
                    Line(fork, next + Ray(a + .37f) * (r * .29f), 1f, Ice * (.8f * light));
                }
                prev = next;
            }
        }
    }

    private static void Arc(Vector2 center, float rx, float ry, float phase, float sweep, float width, Color tint)
    {
        Vector2 radii = new(rx, ry);
        Vector2 prev = center + Ray(phase) * radii;
        for (int i = 1; i <= 7; i++)
        {
            Vector2 next = center + Ray(phase + sweep * i / 7f) * radii;
            Line(prev, next, width, tint);
            prev = next;
        }
    }

    private static void Orb(Vector2 center, float t, float scale, float flash)
    {
        float r = Radius * scale * (1f + .019f * MathF.Cos(t * 7f));
        float light = MathF.Min(1f, scale * 2.5f);
        Layer(Glow, center, r * 3.8f, r * 3f, new Color(7, 23, 102) * (.65f * light));
        Layer(Glow, center, r * 2.8f, r * 2.4f, Sky * (.73f * light));
        Layer(Glow, center + Vector2.UnitY * r, r * 2.1f, r * .21f, Frost * (.48f * light));
        Layer(Mantle, center, r, r, Color.White * light, t * .86f);
        Layer(Vapor, center, r, r, Color.White * light, -1.32f * t);
        Layer(Vapor, center, r * .98f, r, Color.White * (.81f * light), 1.9f * t + .7f);
        Layer(Heart, center, r, r, Color.White * light);
        for (int j = 0; j < 9; ++j)
        {
            float a = t * (j % 2 == 0 ? 2f : -1.24f) + j * MathF.Tau / 9f;
            Arc(center, r * (.55f + .037f * j), r * (.47f + .04f * j), a,
                .78f + .42f * MathF.Cos(t + j), 1f + j % 3 * .26f, Frost * (.76f * light));
        }
        Electricity(center, t, r, light);
        Layer(Glow, center, r * 2.1f, r * .09f, Ice * ((.6f + .31f * flash) * light));
        Layer(Glow, center, r, r * .91f, Ice * (.27f * light));
        if (flash <= .01f) return;
        Star(center, r * 1.7f * flash, Ice * (flash * .8f));
        for (int k = 0; k < 4; ++k)
        {
            float d = r + flash * (24f + 4f * k);
            Arc(center, d, d * .76f, k * MathF.PI / 2f + t * 2f, 1.09f, 1.4f, Frost * (.79f * flash));
        }
    }

    internal static void Active(Vector2 center, float seconds, float axis)
    {
        EnsureAtlas();
        float t = MathF.Max(0f, seconds);
        float scale = Smooth(t / .20f) * (1f + .14f * MathF.Sin(MathF.PI * MathF.Min(t / .36f, 1f)));
        if (t < .32f)
        {
            float q = Smooth(t / .32f);
            float d = 90f * (1f - q) + 6f;
            Layer(Glow, center, d * 1.5f, d, Sky * (.48f * (1f - q)));
            for (int i = 0; i < 48; ++i)
            {
                Vector2 n = Ray(MathF.Tau * Noise(i + 334));
                n.Y *= n.Y > 0f ? .32f : .81f;
                Vector2 p = center + n * (d * (.8f + .45f * Noise(i + 51)));
                Line(p, p + n * 24f, i % 4 == 0 ? 2.2f : 1.25f, Ice * MathF.Sin(q * MathF.PI));
            }
        }
        if (scale < .005f) return;
        Inflow(center, t, MathF.Min(1f, scale));
        Wake(center, t, Math.Clamp(axis, -1f, 1f) * MathF.Min(1f, scale));
        Orb(center, t, scale, 1f - Smooth((t - .09f) / .37f));
    }

    internal static void Close(Vector2 center, float progress)
    {
        if (progress >= 1f) return;
        EnsureAtlas();
        float p = Math.Clamp(progress, 0f, 1f);
        float scale = 1f - Smooth(p);
        if (scale > .005f)
        {
            Inflow(center, p * .21f, scale);
            Orb(center, p * .21f, scale, 0f);
        }
        Layer(Glow, center, 48f * (1f - p), 2.6f, Ice * MathF.Sin(p * MathF.PI));
        Star(center, 10f * (1f - p), Ice * (1f - p));
    }

    // Temporary practice silhouette, centered on the actual target. The dark
    // border remains visible against the white orb throughout a hit flash.
    internal static void Target(Vector2 at, Vector2 size, float flash)
    {
        if (size.X <= 0f || size.Y <= 0f) return;
        EnsureAtlas();
        float hit = Smooth(flash);
        Vector2 unit = new(size.X / 14f, size.Y / 10f);
        Color ink = new(4, 14, 51);
        Color rim = Color.Lerp(new Color(31, 147, 255), new Color(69, 204, 255), hit);
        Color body = Color.Lerp(new Color(9, 47, 117), new Color(225, 255, 255), hit);
        // All rows use the same pixel grid, scaled to the target hitbox.
        void Row(float x, float y, float w, float h, Color color)
            => Bar(at + new Vector2(x, y) * unit, w * unit.X, h * unit.Y, 0f, color);
        Row(0f, -3.5f, 8f, 3f, ink);
        Row(0f, 0f, 12f, 8f, ink);
        Row(0f, 1f, 14f, 4f, ink);
        Row(0f, 4f, 10f, 2f, ink);
        Row(0f, -3f, 8f, 2f, rim);
        Row(0f, 0f, 10f, 6f, rim);
        Row(0f, 1f, 12f, 4f, rim);
        Row(0f, 3f, 10f, 2f, rim);
        Row(0f, -1f, 8f, 4f, body);
        Row(0f, 1f, 10f, 4f, body);
        Row(-2f, -2.5f, 2f, 1f, Color.White);
        Row(-3.5f, -1.5f, 1f, 1f, new Color(161, 251, 255));
        Color eye = Color.Lerp(new Color(143, 254, 255), ink, hit);
        Row(-2.2f, .3f, 1.35f, 2f, eye);
        Row(2.2f, .3f, 1.35f, 2f, eye);
        if (hit > 0f) Star(at + new Vector2(.36f, -.32f) * size, size.X * .32f, Ice * hit);
    }
}
