using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;

namespace FocusProbe;

// One reusable white-mask atlas. The current Game layer uses premultiplied
// alpha, so the inks occlude the scenery while zero-alpha RGB adds light.
internal static class InkVisuals
{
    private static readonly Color Ink = new(3, 3, 13);
    private static readonly Color Edge = new(117, 237, 255);
    private static readonly Color Blue = new(16, 141, 255, 0);
    private static readonly Color Ice = new(140, 255, 255, 0);
    private static readonly Color Red = new(255, 13, 34, 0);
    private static readonly Color Scarlet = new(255, 34, 44);
    private static readonly Rectangle Glow = new(0, 0, 128, 128);
    private static readonly Rectangle Spike = new(128, 0, 128, 128);
    private static readonly Rectangle Brush = new(0, 128, 128, 128);
    private static readonly Rectangle Ring = new(128, 128, 128, 128);
    private static readonly Rectangle Pixel = new(64, 64, 1, 1);
    private static readonly Vector2 Pivot = new(64f, 64f);
    private static readonly Vector2 Root = new(5f, 64f);
    private static Texture2D atlas;

    private static float Sat(float x) => Math.Clamp(x, 0f, 1f);
    private static Vector2 Ray(float a) => new(MathF.Cos(a), MathF.Sin(a));
    private static Vector2 Normal(Vector2 v) => new(-v.Y, v.X);
    private static float Noise(int seed)
    {
        uint n = unchecked((uint)seed * 747796405u + 2891336453u);
        n = unchecked(((n >> (int)((n >> 28) + 4)) ^ n) * 277803737u);
        return ((n >> 22) ^ n) / 4294967296f;
    }

    private static void EnsureAtlas()
    {
        if (atlas != null && !atlas.IsDisposed) return;
        var data = new Color[256 * 256];
        for (int x = 0; x < 128; x++)
        {
            float q = Sat((x - 4.5f) / 118f);
            float envelope = MathF.Min(q * 6f, (1f - q) * 1.2f);
            float fray = .76f + .09f * MathF.Sin(x * .17f) + .15f * Noise(x);
            for (int y = 0; y < 128; y++)
            {
                int i = x + 256 * y;
                float u = x - 63.5f, v = y - 63.5f;
                float r = MathF.Sqrt(u * u + v * v);
                float a = Sat(1.001f - r * r / 3600f);
                data[i] = Color.White * (a * a * a);
                // Acute, slightly asymmetric facets for the flying fragments.
                data[i + 128] = Color.White * Sat(envelope * 54f - MathF.Abs(v + 6f * envelope));
                // Break the tapered tail into filaments but keep an unbroken spine.
                float offset = (MathF.Sin(x * .18f) * 5f + MathF.Sin(x * .51f)) * envelope;
                float width = fray * (1f - .45f * q * Noise(y / 3)) * 56f * envelope;
                data[i + 32768] = Color.White * Sat(width - MathF.Abs(v + offset));
                data[i + 32896] = Color.White * Sat(1.72f - MathF.Abs(r - 59f));
            }
        }
        atlas = new Texture2D(Main.instance.GraphicsDevice, 256, 256);
        atlas.SetData(data);
    }

    internal static void Unload()
    {
        Texture2D old = atlas;
        atlas = null;
        if (old != null) Main.QueueMainThreadAction(old.Dispose);
    }

    private static void Patch(Rectangle cell, Vector2 p, float a, float rx, float ry, Color tint)
    {
        float radius = cell == Ring ? 59f : 60f;
        Main.spriteBatch.Draw(atlas, p, cell, tint, a, Pivot, new Vector2(rx, ry) / radius, SpriteEffects.None, 0f);
    }

    private static void Cut(Vector2 p, float a, float length, float width, Color tint, bool brush = false)
        => Main.spriteBatch.Draw(atlas, p, brush ? Brush : Spike, tint, a, Root,
            new Vector2(length / 118f, width / 108f), SpriteEffects.None, 0f);

    private static void Streak(Vector2 from, Vector2 to, float width, Color color)
    {
        Vector2 d = to - from;
        Main.spriteBatch.Draw(atlas, (from + to) * .5f, Pixel, color, MathF.Atan2(d.Y, d.X),
            new Vector2(.5f), new Vector2(d.Length() + width * .53f, width), SpriteEffects.None, 0f);
    }

    internal static void Flash(Vector2 pos, Vector2 dir, float progress, bool heavy)
    {
        if (progress >= 1f) return;
        EnsureAtlas();
        float fade = 1f - Sat(progress), a = MathF.Atan2(dir.Y, dir.X);
        float size = (heavy ? 1.65f : 1f) * (.6f + .4f * fade);
        Patch(Glow, pos, a, 45f * size, 22f * size, Blue * fade);
        for (int i = -2; i <= 2; i++)
        {
            float angle = a + i * .64f;
            float length = size * (i == 0 ? 42f : Math.Abs(i) == 1 ? 23f : 16f);
            Cut(pos, angle, length, 4f * size, Ink * fade);
            Cut(pos, angle, length * .85f, 1.8f * size, Ice * fade);
        }
        Patch(Glow, pos, a, 16f * size, 14f * size, Ice * fade);
        if (heavy) Patch(Ring, pos + dir * 4f, a, 7f * size, 19f * size, Color.White * fade);
    }

    internal static void Shot(Vector2 pos, Vector2 dir, float distance, bool heavy, int seed)
    {
        EnsureAtlas();
        float a = MathF.Atan2(dir.Y, dir.X), back = a + MathF.PI;
        Vector2 n = Normal(dir);
        float size = heavy ? 1.82f : 1f, len = Math.Clamp(distance + 9f, 10f, heavy ? 135f : 76f);
        float width = size * 16f;
        Patch(Glow, pos, a, 37f * size, 21f * size, Blue);
        // The head stays attached to the simulated projectile. The brush grows
        // out of the muzzle, then progressively sheds angled drops of ink.
        Vector2 tip = pos + dir * (5f * size);
        Cut(tip, back, len, width + 5f, Edge, true);
        Cut(tip, back, len, width, Ink, true);
        for (int i = 0; i < (heavy ? 19 : 10); i++)
        {
            int k = seed + i * 41;
            float q = Noise(k) + distance / (110f * size);
            q -= MathF.Floor(q);
            float side = (i % 2 == 0 ? -1f : 1f) * (.36f + Noise(k + 7) * .55f);
            float spray = i < 5 ? .32f : 1f;
            Vector2 p = pos - dir * (q * len * .82f) + n * (side * width * spray * (.29f + q));
            float l = len * (.08f + .27f * Noise(k + 13)) * (1f - q * .7f);
            float angle = back - side * (.12f + Noise(k + 3) * .22f);
            Cut(p, angle, l, size * (1.5f + Noise(k + 9) * 3f), Ink * (1f - q * q));
            if (i % 3 == 1) Cut(p, angle, l * .85f, 1.35f, Ice * (1f - q));
        }
        if (!heavy)
        {
            Cut(tip, back, len * .46f, 3f, Ink);
            Cut(tip - n * 2f, back, len * .32f, 1.5f, Ice);
            return;
        }
        // Bright third shot. The cool core has a solid white spine even on
        // sunlit terrain, isolated from the aura by bands of near-black ink.
        Patch(Glow, pos - dir * 9f, a, 53f, 25f, Ice * .8f);
        Cut(tip, back, len * .78f, 17f, Edge, true);
        Cut(tip, back, len * .64f, 11f, Color.White);
        Patch(Glow, pos, a, 24f, 17f, Ice);
        Patch(Glow, pos, a, 3.3f, 32f, Ice);
        Patch(Ring, pos - dir * 7f, a, 9f, 19f, Edge);
    }

    private static void Bolt(Vector2 p, float angle, float length, float fade, int seed)
    {
        Vector2 d = Ray(angle), n = Normal(d), last = p;
        for (int j = 1; j <= 7; j++)
        {
            float q = j / 7f;
            float bend = (j % 2 == 0 ? 1f : -1f) * (.025f + .08f * Noise(seed + j));
            Vector2 next = p + length * (d * q + n * bend);
            float w = 1f + 3f * (1f - q);
            Streak(last, next, w + 5f, Red * (.56f * fade));
            Streak(last, next, w + 2.6f, Scarlet * fade);
            Streak(last, next, w, Ink * fade);
            if (j == 3 || j == 5)
            {
                float fork = angle + (j == 3 ? -.68f : .8f);
                Vector2 kink = next + Ray(fork) * (length * .14f);
                Streak(next, kink, 3f, Scarlet * fade);
                Streak(next, kink, 1.2f, Ink * fade);
                Cut(kink, fork - .64f, length * .22f, 3f, Scarlet * fade);
                Cut(kink, fork - .64f, length * .19f, 1.4f, Ink * fade);
            }
            last = next;
        }
    }

    internal static void Impact(Vector2 pos, Vector2 dir, float progress, bool heavy, bool critical, float radius, int seed)
    {
        if (progress >= 1f) return;
        EnsureAtlas();
        float t = Sat(progress), fade = 1f - t, travel = 1f - fade * fade * fade;
        float a = MathF.Atan2(dir.Y, dir.X), power = heavy ? 1.75f : 1f;
        float punch = Sat(1f - t * 2.1f);
        Patch(Glow, pos, a, 70f * power, 51f * power, Blue * fade);
        if (heavy && radius > 0f)
        {
            // Coast at the actual splash radius before the outline fades.
            float v = Sat(1f - t / .57f), r = radius * (1f - .88f * v * v * v);
            float alpha = Sat(fade * 1.7f);
            Patch(Ring, pos, 0f, r * .93f, r * .93f, Blue * alpha);
            Patch(Ring, pos, 0f, r * .98f, r * .98f, Ink * (.93f * alpha));
            Patch(Ring, pos, 0f, r, r, Edge * alpha);
            Patch(Ring, pos, 0f, r, r, Ice * (.65f * alpha));
        }
        int count = heavy ? 42 : 21;
        for (int i = 0; i < count; i++)
        {
            int k = seed + i * 29;
            // Alternate radial shrapnel with a narrower forward fan.
            bool fan = i % 3 == 0;
            float b = a + (fan ? (Noise(k) - .5f) * 1.14f : i * 2.39996f + Noise(k + 14) * .57f);
            float size = (.45f + .55f * Noise(k + 8)) * power;
            Vector2 p = pos + Ray(b) * (travel * size * (fan ? 54f : 39f)) + Vector2.UnitY * (12f * t * t);
            float l = (fan ? 48f : 28f) * size * (.45f * fade + .55f);
            float w = size * (2.5f + Noise(k + 3) * 6f) * (.26f + .74f * fade);
            float angle = b + t * (Noise(k + 1) - .5f) * 1.4f;
            float alpha = Sat(fade * (1.15f + Noise(k + 6)));
            Cut(p, angle, l + 2f, w + 2f, Edge * alpha);
            Cut(p, angle, l, w, Ink * alpha);
            if (i % 5 == 0) Cut(p, b, l * 1.46f, 1.4f, Ice * alpha);
        }
        if (critical)
        {
            float alpha = Sat(fade * 2.25f);
            Patch(Glow, pos, a, 73f * power, 53f * power, Red * (.69f * alpha));
            for (int i = 0; i < 6; i++)
            {
                float angle = a + i * MathF.Tau / 6f + .48f * Noise(seed + i);
                float len = (54f + Noise(seed + i + 11) * 38f) * (.82f + .56f * travel) * (heavy ? 1.27f : 1f);
                Bolt(pos, angle, len, alpha, seed + i * 31);
            }
        }
        if (punch <= 0f) return;
        Color flare = critical ? new Color(255, 64, 66, 0) : Ice;
        Patch(Glow, pos, a, 44f * power, 39f * power, flare * punch);
        Patch(Glow, pos, a, 95f * power, 5f * power, flare * punch);
        for (int j = 0; j < 4; j++)
            Cut(pos, a + j * MathHelper.PiOver2, (j == 0 ? 62f : 29f) * power * punch,
                9f * power, Color.White * punch);
    }
}
