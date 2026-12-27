using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;
using Terraria.GameContent;

namespace FocusProbe;

// Draw in the existing Game-scale batch, below the cursor and vanilla HUD.
// All coordinates have already had Main.screenPosition subtracted. No render
// state, simulation state, random stream or per-frame particle list is needed.
internal static class RedVisuals
{
    private static readonly Rectangle Texel = new(0, 0, 1, 1);
    private static readonly Vector2 Half = new(.5f, .5f);
    // Zero-alpha RGB contributes light in the premultiplied AlphaBlend batch.
    private static readonly Color Glow = new(210, 5, 29, 0);
    private static readonly Color Hot = new(255, 140, 126, 0);
    private static readonly Color Rose = new(255, 42, 58, 0);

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

    private static Vector2 Polar(float a, float r) => new(MathF.Cos(a) * r, MathF.Sin(a) * r);

    private static void Bar(Vector2 center, float length, float width, float angle, Color color)
        => Main.spriteBatch.Draw(TextureAssets.MagicPixel.Value, center, Texel, color,
            angle, Half, new Vector2(length, width), SpriteEffects.None, 0f);

    private static void Line(Vector2 a, Vector2 b, float width, Color color)
    {
        Vector2 delta = b - a;
        Bar((a + b) * .5f, delta.Length() + .65f, width, MathF.Atan2(delta.Y, delta.X), color);
    }

    private static void Core(Vector2 center, float intensity)
    {
        // A fixed nine-pixel, shaded red center stays legible through the bloom.
        for (int i = 0; i < 10; i++)
        {
            float angle = i * MathF.PI / 10f;
            Bar(center, 32f, 5f, angle, Glow * (.13f * intensity));
            Bar(center, 16f, 6f, angle, Hot * (.13f * intensity));
        }
        Bar(center, 42f, 1f, 0f, Hot * (.55f * intensity));
        Bar(center, 7f, 9f, 0f, new Color(255, 162, 151));
        Bar(center, 9f, 7f, 0f, new Color(255, 162, 151));
        Bar(center, 7f, 7f, 0f, new Color(173, 0, 32));
        Bar(center - Vector2.One, 5f, 5f, 0f, new Color(244, 11, 38));
        Bar(center + new Vector2(-2f, -2f), 3f, 1f, -.38f, new Color(255, 226, 197));
    }

    // Compress the lower half of the spiral to keep the ground visible.
    private static Vector2 Flow(Vector2 center, float angle, float u, float offset)
    {
        float a = angle + 1.98f * u;
        float r = 5f + 80f * u;
        float x = MathF.Cos(a), y = MathF.Sin(a);
        float dy = r * y + offset * x;
        return center + new Vector2(r * x - offset * y, dy * (dy > 0f ? .48f : .87f));
    }

    internal static void Charge(Vector2 center, float seconds, float power)
    {
        float t = MathF.Max(0f, seconds);
        float level = Smooth(power), fade = Smooth(t / .16f);
        float q = MathF.Min(t, 1.12f);
        // Integrate angular speed to avoid a jump when full charge is reached.
        float spin = t + 1.27f * q * (2f * t - q);
        float phase = .73f - spin;
        float cycles = t < .46f ? t / .46f : t < .82f ? 1f + (t - .46f) / .36f
            : t < 1.12f ? 2f + (t - .82f) / .30f : 3f + (t - 1.12f) / .61f;
        float beat = cycles - MathF.Floor(cycles);
        float crest = 1f - beat * beat;
        // Soft red spill built out of overlapping narrow wedges.
        for (int i = 0; i < 32; ++i)
        {
            float a = i * MathF.PI / 32f;
            float extent = 82f + 9f * MathF.Sin(6f * a + phase * 3f);
            Bar(center, extent, 7f, a, Glow * (fade * (.055f + .038f * level)));
        }
        for (int arm = 0; arm < 3; arm++)
        {
            float angle = phase + arm * MathF.Tau / 3f;
            Vector2 prev = Flow(center, angle, 1f, 0f);
            for (int i = 17; i >= 0; i--)
            {
                float u = i / 18f;
                float wave = 1f - Smooth(MathF.Abs(u - crest) * 5f);
                float light = fade * (1f - Smooth((u - .66f) * 3f));
                float width = (3f + 19f * u) * (1f - .5f * Smooth((u - .73f) * 4f));
                width *= .92f + .18f * wave + .08f * MathF.Cos(14f * u + spin + arm);
                Vector2 next = Flow(center, angle, u, MathF.Sin(u * 7f + arm + spin) * u * 4f);
                Line(prev, next, width * 1.6f, Glow * (light * (.15f + .1f * level)));
                Line(prev, next, width, new Color(224, 13, 39) * (light * (.62f + .22f * level)));
                Line(prev, next, width * (.28f + .21f * wave),
                    Hot * (light * (.16f + .36f * level + .44f * wave)));
                prev = next;
            }

            // Seeds travel with the stream. Each pulse lights a different arc
            // between two ribbons, with a stable jagged path during its life.
            for (int i = 0; i < 19; i++)
            {
                int id = arm * 100 + i;
                float age = Noise(id) + .73f * t + spin * (.2f + .32f * Noise(id + 54));
                age -= MathF.Floor(age);
                float u = 1f - age * age;
                float off = (Noise(id + 25) - .5f) * (7f + u * 30f);
                Vector2 head = Flow(center, angle, u, off);
                Vector2 tail = Flow(center, angle, MathF.Min(1f, u + .025f + .05f * age), off);
                float light = fade * Smooth(age * 4f) * (.55f + .45f * level);
                Line(head, tail, i % 5 == 0 ? 2.2f : 1.15f, (i % 3 == 0 ? Hot : Rose) * light);
                if (i % 3 == 0)
                    Bar(head, 2.3f, 2.3f, age * MathF.PI, Hot * light);
            }

            float spark = cycles - (.31f + arm * .19f);
            if (spark < 0f) continue;
            int seed = (int)spark * 77 + arm * 833;
            float life = spark - MathF.Floor(spark);
            float strength = fade * Smooth(life * 10f) * (1f - Smooth((life - .42f) / .36f));
            if (strength < .02f) continue;
            float reach = MathF.Min(1f, life * 4.3f);
            angle += 1.02f;
            prev = Flow(center, angle, 1f, 0f);
            for (int i = 1; i <= 12; i++)
            {
                float u = 1f - MathF.Min(reach, i / 12f);
                float jag = (Noise(seed + i * 21) - .5f) * (8f + 13f * u);
                Vector2 next = Flow(center, angle, u, jag);
                Line(prev, next, 3.7f, Glow * (.64f * strength));
                Line(prev, next, 1f + .5f * level, Hot * strength);
                if (i % 4 == 2)
                    Line(next, Flow(center, angle, u + .07f, jag * 2f), 1f, Rose * strength);
                prev = next;
                if (i >= reach * 12f) break;
            }
        }
        Core(center, .62f + .32f * level + .14f * Smooth((beat - .71f) * 3.5f));
    }

    internal static void Shot(Vector2 center, Vector2 direction, float traveled, float power)
    {
        float length = Math.Clamp(traveled, 0f, 58f);
        Vector2 normal = new(-direction.Y, direction.X);
        for (int i = 9; i >= 0; i--)
        {
            float u = i / 10f;
            Vector2 a = center - direction * (length * u);
            Vector2 b = a - direction * (.10f * length);
            Line(a, b, 15f * (1f - u), Glow * (.40f * (1f - u)));
            Line(a, b, 8f * (1f - u), new Color(247, 21, 47) * (1f - u * .78f));
            Line(a, b, 4f * (1f - u), Hot * (1f - u));
            float off = (i % 2 == 0 ? -1f : 1f) * (4f + Noise(i + 30) * 6f);
            Vector2 p = a + normal * off;
            Line(p, p - direction * (length * .09f), 1f, Rose * (.7f * (1f - u)));
        }
        Core(center, .83f + .17f * Smooth(power));
    }

    internal static void Burst(Vector2 center, float radius, float progress, float power)
    {
        if (progress < 0f || progress >= 1f || radius <= 0f) return;
        float remaining = 1f - progress;
        float r = radius * (1f - .94f * remaining * remaining * remaining);
        float fade = 1f - Smooth((progress - .28f) / .72f);
        float flash = 1f - Smooth(progress / .42f);
        float width = 1.2f + 2.4f * remaining + Smooth(power);
        Vector2 prev = Vector2.UnitX * r;
        for (int i = 1; i <= 52; i++)
        {
            Vector2 next = Polar(i * MathF.Tau / 52f, r);
            Line(center + prev, center + next, width * 3.4f, Glow * (.49f * fade));
            Line(center + prev, center + next, width * 1.8f, new Color(245, 18, 43) * (.85f * fade));
            Line(center + prev, center + next, width * .74f, Hot * fade);
            Line(center + prev * .88f, center + next * .88f, 1f, Rose * (.72f * fade));
            if (i % 4 < 2)
                Line(center + prev * 1.06f, center + next * 1.06f, 1.4f, Rose * (.84f * fade));
            prev = next;
        }
        for (int i = 0; i < 34; i++)
        {
            Vector2 ray = Polar(MathF.Tau * Noise(i + 682), r * (.38f + .97f * Noise(i + 171)));
            Line(center + ray, center + ray * (1f - .19f * fade * Noise(i)),
                1f + Noise(i + 21), (i % 3 == 0 ? Hot : Rose) * fade);
        }
        if (flash > 0f)
        {
            for (int i = 0; i < 12; i++)
                Bar(center, 52f * flash, 5f, i * MathF.PI / 12f, Hot * (.24f * flash));
            Bar(center, 1.8f * radius * flash, 3f, 0f, Hot * flash);
            Bar(center, radius * flash, 1.5f, MathF.PI / 2f, Hot * flash);
        }
    }
}
