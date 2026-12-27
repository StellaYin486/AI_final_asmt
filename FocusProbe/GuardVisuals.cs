using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;

namespace FocusProbe;

// Coordinates are in the Game layer. Draw calls consume simulation ages only.
// RGB with zero alpha adds light under the existing premultiplied batch.
internal static class GuardVisuals
{
    private static readonly Color Deep = new(7, 16, 39);
    private static readonly Color Dark = new(41, 13, 23);
    private static readonly Color Aqua = new(64, 225, 255);
    private static readonly Color Ice = new(215, 253, 255);
    private static readonly Color Gold = new(255, 188, 45);
    private static readonly Color Lemon = new(255, 247, 163);
    private static readonly Color AzureLight = new(35, 169, 255, 0);
    private static readonly Color GoldLight = new(255, 116, 8, 0);
    private static readonly Vector2 Half = new(.5f);
    private static readonly Rectangle Pixel = new(31, 31, 1, 1);
    private static readonly Rectangle Lens = new(0, 0, 64, 64);
    private static readonly Rectangle Sliver = new(64, 0, 64, 64);
    private static Texture2D atlas;

    private static float Sat(float t) => Math.Clamp(t, 0f, 1f);
    private static Vector2 Ray(float a) => new(MathF.Cos(a), MathF.Sin(a));
    private static float Noise(int i)
    {
        uint x = unchecked((uint)i * 747796405u + 2891336453u);
        x = unchecked(((x >> (int)((x >> 28) + 4)) ^ x) * 277803737u);
        return ((x >> 22) ^ x) / 4294967296f;
    }

    private static void EnsureAtlas()
    {
        if (atlas != null && !atlas.IsDisposed) return;
        var pixels = new Color[128 * 64];
        for (int y = 0; y < 64; ++y)
        for (int x = 0; x < 64; ++x)
        {
            float u = x - 31.5f, v = y - 31.5f;
            float k = Sat(1.002f - (u * u + v * v) / 900f);
            pixels[x + y * 128] = Color.White * (k * k * k);
            float width = MathF.Min((x - 2f) * 1.8f, (61f - x) * .64f);
            pixels[x + 64 + y * 128] = Color.White * Sat(width - MathF.Abs(v));
        }
        atlas = new Texture2D(Main.instance.GraphicsDevice, 128, 64);
        atlas.SetData(pixels);
    }

    internal static void Unload()
    {
        Texture2D old = atlas;
        atlas = null;
        if (old != null) Main.QueueMainThreadAction(old.Dispose);
    }

    private static void Glow(Vector2 p, float angle, float rx, float ry, Color c) =>
        Main.spriteBatch.Draw(atlas, p, Lens, c, angle, new Vector2(32f),
            new Vector2(rx, ry) / 30f, SpriteEffects.None, 0f);

    private static void Chip(Vector2 p, float angle, float length, float width, Color c) =>
        Main.spriteBatch.Draw(atlas, p, Sliver, c, angle, new Vector2(3f, 32f),
            new Vector2(length / 58f, width / 55f), SpriteEffects.None, 0f);

    private static void Line(Vector2 a, Vector2 b, float width, Color c)
    {
        Vector2 d = b - a;
        Main.spriteBatch.Draw(atlas, (a + b) * .5f, Pixel, c, MathF.Atan2(d.Y, d.X),
            Half, new Vector2(d.Length() + width * .36f, width), SpriteEffects.None, 0f);
    }

    // Two slender caustics meet at the contact. Their ends taper and fade
    // independently so even a long slide never outlines an entire shield.
    private static void Arc(Vector2 p, float a, float r, float halfSpan, float width, Color c)
    {
        Vector2 prev = p + Ray(a - halfSpan) * r;
        for (int i = 1; i <= 12; ++i)
        {
            float q = (i - 6) / 6f;
            float f = 1f - MathF.Abs(q - 1f / 12f);
            Vector2 next = p + Ray(a + halfSpan * q) * r;
            Line(prev, next, .8f + f * width, c * Sat(2.3f * f));
            prev = next;
        }
    }

    internal static void Contact(Vector2 center, Vector2 normal, float radius, int age)
    {
        EnsureAtlas();
        float a = MathF.Atan2(normal.Y, normal.X);
        float pulse = .57f + .12f * MathF.Cos(age * .12f) + .29f * Sat(1f - age / 12f);
        Glow(center + normal * radius, a, 10f, 21f, AzureLight * pulse);
        Arc(center, a, radius, .63f, 3f, Deep * pulse);
        Arc(center, a, radius, .56f, 1f, Ice * pulse);
        Arc(center - normal * 9f, a + .1f, radius + 6f, .42f, .6f, Aqua * pulse);
    }

    internal static void Block(Vector2 center, Vector2 normal, float radius, int age, int seed)
    {
        if (age < 0 || age >= 30) return;
        EnsureAtlas();
        float a = MathF.Atan2(normal.Y, normal.X);
        float spread = Sat((age - 8f) / 21f), fade = Sat((30f - age) / 13f);
        float open = .52f + .46f * Sat(age / 5f) + .27f * spread;
        float flash = MathF.Max(Sat(1f - age / 5f), Sat(1f - MathF.Abs(age - 10f) / 5f));
        Vector2 point = center + normal * radius;
        Glow(point, a, 20f, 44f, AzureLight * (.8f * fade));
        Arc(center, a, radius, open, 4f, Deep * (.9f * fade));
        Arc(center, a, radius, open, 1.7f, Ice * fade);
        Arc(center - normal * 16f, a + .12f, radius + 12f, open * .64f, .8f, Aqua * fade);
        Arc(center + normal * 12f, a - .23f, radius - 8f, open * .88f, .7f, Aqua * fade);
        Glow(point, a, 6f, 45f, Ice * (.68f * flash));
        if (age <= 11)
        {
            float hold = Sat((12f - age) * .25f);
            Vector2 tip = point + normal * 2f;
            Glow(tip, a, 26f, 16f, GoldLight * hold);
            Chip(tip - normal * 2f, a, 18f, 10f, Dark * hold);
            Chip(tip, a, 14f, 8f, Gold * hold);
            Chip(tip + normal, a, 10f, 4f, Color.White * hold);
        }
        if (age <= 8) return;
        for (int i = 0; i < 20; ++i)
        {
            int k = unchecked(seed * 97 + i * 37);
            float sign = i % 2 == 0 ? -1f : 1f;
            float t = Sat(spread * 1.25f - .23f * Noise(k));
            if (t <= 0f || t >= 1f) continue;
            float angle = a + sign * (1.5f - .83f * Noise(k + 3)) * (2f - t) * t;
            float r = radius + 1f + Noise(k + 8) * (5f + 20f * t * t);
            Vector2 p = center + Ray(angle) * r;
            float b = angle + sign * (1.56f - .43f * t);
            float length = (5f + 21f * Noise(k + 6)) * (1f - t);
            float alpha = fade * Sat((1f - t) * 3f);
            Chip(p, b, length + 2f, 4f, Deep * (.78f * alpha));
            Chip(p, b, length, 2.6f, (i % 3 == 0 ? Lemon : Ice) * alpha);
            if (i % 4 == 0) Glow(p, b, 13f, 5f, AzureLight * alpha);
        }
    }

    private static void Column(float x, float width, Color c) =>
        Main.spriteBatch.Draw(atlas, new Vector2(x, Main.screenHeight * .5f), Pixel, c, 0f,
            Half, new Vector2(width, Main.screenHeight + 64f), SpriteEffects.None, 0f);

    internal static void Warning(float x, float halfWidth, int age, int trackTicks, int lockTicks, bool frozen)
    {
        EnsureAtlas();
        bool locked = age >= trackTicks;
        float q = Sat((age - trackTicks) / (float)Math.Max(1, lockTicks));
        Color dark = frozen ? Deep : Dark;
        Color edge = frozen ? Aqua : Gold;
        Color core = frozen ? Ice : Lemon;
        Color glow = frozen ? AzureLight : GoldLight;
        Column(x, 2f * halfWidth, dark * (locked ? .18f : .09f));
        Column(x, 2f * halfWidth, glow * (.055f + .10f * q));
        for (int side = -1; side <= 1; side += 2)
        {
            float rail = x + side * halfWidth;
            // The solid edge always coincides with the collision boundary.
            // Only the outer ticks and inward pointers advance during lock.
            Column(rail, 5f, dark * .91f);
            Column(rail, locked ? 3f : 1.5f, edge);
            Column(rail, 1f, core);
            float offset = side * (5f + (locked ? 11f * (1f - q) : 11f));
            for (float y = (age * (locked ? 2 : 1)) % 64 - 64; y < Main.screenHeight + 64; y += 64)
            {
                Vector2 top = new(rail + offset, y);
                Vector2 end = top + new Vector2(0f, locked ? 37f : 23f);
                Line(top, end, 4.6f, dark * .9f);
                Line(top, end, 2f, edge);
                Vector2 tip = new(rail, y + 49f);
                for (int dir = -1; dir <= 1; dir += 2)
                {
                    Vector2 wing = tip + new Vector2(offset + side * 3f, dir * 8f);
                    Line(wing, tip, 5f, dark);
                    Line(wing, tip, 2.4f, locked ? core : edge);
                }
                if (locked) Glow(tip, 0f, 15f, 24f, glow * (.28f + .55f * q));
            }
        }
    }

    internal static void Strike(float x, float halfWidth, int age, Vector2 hurtCenter, bool hit)
    {
        if (age < 0 || age >= 24) return;
        EnsureAtlas();
        float t = age / 24f, f = 1f - t, flash = Sat(1f - age / 10f);
        Column(x, 2f * halfWidth, Dark * (.82f * flash));
        Column(x, 2f * halfWidth, GoldLight * (.7f * f * f));
        Column(x, .9f + halfWidth * flash, Lemon * f);
        Column(x, 1.8f + 8f * flash, Color.White * f);
        for (int side = -1; side <= 1; side += 2)
        {
            Column(x + side * halfWidth, 3.4f, Gold * (f * f));
            for (int i = 0; i < 20; ++i)
            {
                int k = i * 41 + side;
                float y = Noise(k) * (Main.screenHeight + 170f) - 170f + t * 145f;
                float dx = halfWidth * (.28f + Noise(k + 1) * .72f);
                Vector2 p = new(x + side * dx, y);
                Chip(p, MathHelper.PiOver2, 18f + 121f * Noise(k + 8), 2f + 5f * flash, Lemon * (f * f));
            }
        }
        if (hit) Breach(hurtCenter, age);
    }

    // Anchor the crack at the point of contact, even if the player moves on.
    internal static void Breach(Vector2 hurtCenter, int age)
    {
        if (age < 0 || age >= 24) return;
        EnsureAtlas();
        float t = age / 24f, f = 1f - t, flash = Sat(1f - age / 10f);
        Glow(hurtCenter, 0f, 120f, 12f, GoldLight * f);
        Glow(hurtCenter, 0f, 66f, 45f, GoldLight * flash);
        for (int i = 0; i < 8; ++i)
        {
            float a = i * MathF.Tau / 8f + .23f + Noise(i) * .3f;
            Vector2 d = Ray(a), n = new(-d.Y, d.X);
            float length = (38f + Noise(i + 48) * 37f) * (1f - .39f * flash);
            Vector2 p = hurtCenter + d * (4f + 16f * t);
            for (int j = 1; j <= 4; ++j)
            {
                Vector2 next = hurtCenter + d * (length * j / 4f + 16f * t)
                    + n * ((j % 2 == 1 ? 1f : -1f) * (2f + 5f * Noise(i * 12 + j)));
                Line(p, next, 1.6f + (5 - j) * f, Dark * f);
                Line(p + n, next + n, 1.5f, Ice * f);
                if (j == 2) Chip(next, a + .62f, 20f * f, 3.5f, Deep * f);
                p = next;
            }
        }
    }
}
