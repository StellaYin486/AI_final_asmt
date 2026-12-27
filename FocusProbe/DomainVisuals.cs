using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;

namespace FocusProbe;

// A luminous horizon high above the fixed cast point. The caller draws this in
// the Game layer, below the HUD. Draw never advances or freezes world objects.
internal static partial class DomainVisuals
{
    private const float FootRadius = 108f;
    private const float ExpandedAt = DomainField.ExpansionTicks / 60f;
    private const float Stop = DomainField.FreezeTicks / 60f;
    private const float End = DomainField.Lifetime / 60f;
    private static readonly Color Blue = new(43, 113, 255, 0);
    private static readonly Color Aqua = new(85, 225, 255, 0);
    private static readonly Color Pearl = new(220, 245, 255, 0);
    private static readonly Color Violet = new(141, 58, 255, 0);
    private static readonly Color[] Spectrum = {
        Aqua, new(171, 92, 255, 0), new(103, 163, 255, 0), new(65, 255, 221, 0),
        new(141, 156, 255, 0), new(226, 106, 255, 0), new(97, 219, 255, 0), Blue,
        new(211, 184, 255, 0), new(253, 186, 105, 0), new(48, 163, 255, 0)
    };
    private static readonly Rectangle Sky = new(0, 0, 384, 384);
    private static readonly Rectangle Glow = new(384, 0, 128, 128);
    private static readonly Rectangle Needle = new(384, 128, 128, 128);
    private static readonly Rectangle Dust = new(384, 256, 128, 128);
    private static readonly Rectangle Pixel = new(448, 64, 1, 1);
    private static readonly Vector2 Half = new(.5f, .5f);
    private static readonly Vector2 Pivot = new(64f, 64f);
    private static Texture2D atlas;

    private static float Smooth(float x)
    {
        x = Math.Clamp(x, 0f, 1f);
        return x * x * (3f - 2f * x);
    }

    private static float Noise(int id)
    {
        uint n = unchecked((uint)id * 747796405u + 2891336453u);
        n = unchecked(((n >> (int)((n >> 28) + 4)) ^ n) * 277803737u);
        return ((n >> 22) ^ n) / 4294967296f;
    }

    private static float Frac(float t) => t - MathF.Floor(t);
    private static Vector2 Ray(float angle) => new(MathF.Cos(angle), MathF.Sin(angle));

    // One atlas for a feathered night sky, a bloom kernel, tapered spectral
    // streaks and translucent clouds. Keep a clear strip along the walk plane.
    private static void EnsureAtlas()
    {
        if (atlas != null && !atlas.IsDisposed) return;
        var pixels = new Color[512 * 384];
        for (int y = 0; y < 384; ++y)
        {
            float v = (y - 191.5f) / 190f;
            float tint = .29f + .63f * Smooth((-v - .114f) / .16f) + .17f * Smooth((v - .01f) / .16f);
            Color sky = Color.Lerp(new Color(4, 3, 21), new Color(8, 17, 54), Smooth(1f - MathF.Abs(v + .32f) * 3f));
            for (int x = 0; x < 384; ++x)
            {
                float u = (x - 191.5f) / 190f;
                pixels[x + y * 512] = sky * (tint * Smooth((1f - u * u - v * v) * 15f));
            }
        }
        for (int y = 0; y < 128; ++y)
        for (int x = 0; x < 128; ++x)
        {
            int i = x + 384 + 512 * y;
            float u = (x - 63.5f) / 62f, v = (y - 63.5f) / 62f;
            float a = Math.Clamp((1f - u * u - v * v) * 1.003f, 0f, 1f);
            pixels[i] = Color.White * (a * a * a);
            float q = (u + 1f) * .5f;
            float w = MathF.Min(q / .82f, (1f - q) / .18f);
            pixels[i + 65536] = Color.White * (Smooth((w - MathF.Abs(v)) * 12f) * Smooth(1.5f * q));
            float billow = v + .14f * MathF.Sin(u * 5f) + .07f * MathF.Sin(u * 17f + v * 6f);
            float dust = Smooth(1f - MathF.Abs(billow) * 1.32f) * a;
            pixels[i + 131072] = Color.White * (dust * (.68f + .26f * MathF.Cos(24f * billow + u * 5f)));
        }
        atlas = new Texture2D(Main.instance.GraphicsDevice, 512, 384);
        atlas.SetData(pixels);
    }

    internal static void Unload()
    {
        UnloadCutIn();
        Texture2D old = atlas;
        atlas = null;
        if (old != null) Main.QueueMainThreadAction(old.Dispose);
    }

    private static void Patch(Rectangle source, Vector2 at, float rx, float ry, Color tint, float angle = 0f)
        => Main.spriteBatch.Draw(atlas, at, source, tint, angle, Pivot,
            new Vector2(rx / 62f, ry / 62f), SpriteEffects.None, 0f);

    private static void Bar(Vector2 at, float w, float h, float angle, Color tint)
        => Main.spriteBatch.Draw(atlas, at, Pixel, tint, angle, Half, new Vector2(w, h), SpriteEffects.None, 0f);

    private static void Line(Vector2 from, Vector2 to, float width, Color tint)
    {
        Vector2 d = to - from;
        Bar((from + to) * .5f, d.Length() + .63f, width, MathF.Atan2(d.Y, d.X), tint);
    }

    private static void Star(Vector2 center, float r, Color tint)
    {
        Patch(Glow, center, r * 1.5f, r * 1.18f, tint * .52f);
        Bar(center, 2f * r, 1.35f, 0f, tint);
        Bar(center, r * 1.48f, 1.1f, MathF.PI / 2f, tint);
    }

    private static void Seal(Vector2 feet, float t, float q)
    {
        float r = FootRadius * q;
        Patch(Glow, feet, r * 1.6f, r * .31f, Blue * (.7f * q));
        Patch(Glow, feet, r, r * .21f, Aqua * (.24f * q));
        for (int j = 0; j < 3; ++j)
        {
            float a = j * 1.51f + t;
            Vector2 radii = new Vector2(1f, .21f) * (r * (1f - j * .076f));
            Vector2 prev = feet + Ray(a) * radii;
            for (int i = 1; i <= 34; ++i)
            {
                Vector2 next = feet + Ray(a + 4.86f * i / 34f) * radii;
                Line(prev, next, j == 0 ? 1.55f : 1f, (j == 1 ? Blue : Aqua) * (.85f * q));
                prev = next;
            }
        }
        for (int i = 0; i < 58; ++i)
        {
            Vector2 n = Ray(Noise(i + 140) * MathF.Tau + t * .45f);
            n.Y *= .21f;
            Bar(feet + n * (r * MathF.Sqrt(Noise(i + 199))), 1.4f, 1.3f, 0f, Pearl * (.71f * q));
            if (i >= 20) continue;
            float k = Frac(t * .74f + Noise(i + 51));
            Vector2 p = feet + new Vector2((Noise(i + 31) - .5f) * 1.78f * r, -3f - .55f * r * k);
            Bar(p, 1f, 5f, 0f, Aqua * (.68f * (1f - k) * q));
        }
    }

    internal static void Charge(Vector2 hand, Vector2 feet, float seconds)
    {
        EnsureAtlas();
        float t = MathF.Max(0f, seconds), q = Smooth(t / (DomainField.HoldMs * .001f));
        float load = Smooth((q - .91f) / .09f);
        if (q > .001f) Seal(feet, t, q);
        for (int i = 0; i < 42; ++i)
        {
            float phase = Frac(t * (i < 18 ? 1.28f : 1.8f) + Noise(i + 40));
            Vector2 n = Ray(Noise(i + 140) * MathF.Tau);
            n.Y *= .56f;
            float r = 5f + (i < 18 ? 28f : 307f) * (1f - phase) * (1f - phase);
            Vector2 pos = hand + n * r;
            float light = MathF.Sin(phase * MathF.PI) * (i < 18 ? .56f + q * .39f : .64f * load);
            Line(pos, pos + n * (1f + r * .38f), 1.1f, (i < 18 ? Pearl : Aqua) * light);
        }
        Patch(Glow, hand, 18f + 16f * q, 17f + 9f * q, Blue * (.63f + .37f * q));
        Patch(Glow, hand, 27f + load * 99f, 2.7f, Pearl * (.49f + load * .51f));
        Star(hand, 4f + 5f * q, Pearl);
        // The caller only draws Charge after LOCK. Time saturates the pose and
        // cannot turn a held, interrupted or cancelled seal into a release.
        if (SorcererLayer.Portrait==null || !Terraria.ModLoader.ModContent.GetInstance<FocusSystem>().BattleActive)
            DrawCutIn(MathF.Min(t, DomainField.HoldMs * .001f), q);
    }

    // Positions below are in the expanding unit ellipse. The horizontal band
    // converges on the same elevated point as the perspective streaks.
    private static void Galaxy(Vector2 origin, Vector2 size, float y, float t, float opacity)
    {
        float tilt = MathF.Atan2(-.17f * size.Y, size.X);
        Vector2 focus = origin + Vector2.UnitY * (size.Y * y);
        Patch(Glow, focus, size.X * .8f, size.Y * .21f, Blue * (.49f * opacity), tilt);
        for (int i = 0; i < 37; ++i)
        {
            float x = Noise(i + 392) * 1.68f - .84f;
            float h = y - x * .17f + .027f * MathF.Sin(x * 11f + t * .26f)
                + .035f * (Noise(i + 92) - .5f) + .008f * MathF.Sin(i + t);
            float w = MathF.Min(.10f + Noise(i + 125) * .27f, .94f - MathF.Sqrt(x * x + h * h));
            if (w < .01f) continue;
            Vector2 p = origin + new Vector2(x, h) * size;
            Color color = i % 3 == 0 ? Aqua : x > 0f ? Violet : Blue;
            Patch(Dust, p, w * size.X, (.025f + Noise(i + 63) * .068f) * size.Y,
                color * ((.21f + .22f * Noise(i + 251)) * opacity), tilt);
        }
        for (int i = 0; i < 435; ++i)
        {
            float x = (Noise(i + 262) - .5f) * 1.87f;
            float scatter = Noise(i + 61) + Noise(i + 71) + Noise(i + 398) - 1.5f;
            float h = i % 3 == 0 ? (Noise(i + 11) - .5f) * 1.91f
                : y - .17f * x + .095f * scatter + .028f * MathF.Sin(10f * x);
            if (x * x + h * h > .93f) continue;
            Vector2 p = origin + new Vector2(x, h + .002f * MathF.Sin(i + t)) * size;
            float light = (.64f + .3f * MathF.Cos(i + t * 1.83f)) * opacity;
            float d = .81f + 1.38f * MathF.Pow(Noise(i + 501), 3f);
            if (i % 29 == 1) Star(p, 2.5f + 2f * d, Spectrum[i % Spectrum.Length] * light);
            else Bar(p, d, d, 0f, Pearl * (light * (.38f + .42f * Noise(i + 82))));
        }
    }

    private static void Rush(Vector2 origin, Vector2 size, float y, float t, float burst, float opacity)
    {
        // Three depth planes with different speeds. Use a tapered texel strip
        // per streak, with cyan/violet split edges only in the nearest plane.
        const int count = 384;
        for (int i = 0; i < count; ++i)
        {
            bool near = i % 12 < 2, mid = i % 12 < 7;
            float speed = (near ? .73f : mid ? .42f : .21f) * (.81f + .61f * Noise(i + 501));
            float z = Frac(Noise(i + 420) + speed * t);
            float d = z * z;
            Vector2 n = Ray(MathF.Tau * (i / (float)count + .017f * Noise(i + 240)));
            Vector2 source = new((Noise(i + 314) - .5f) * .20f, y + (Noise(i + 344) - .5f) * .046f);
            Vector2 span = new Vector2(n.X, n.Y * .82f) * .975f - source;
            Vector2 head = source + span * d;
            // Taper the light as the trajectory crosses the combat plane.
            float density = .095f + .905f * Smooth((-head.Y - .09f) / .17f);
            float light = opacity * density * Smooth(z * 4f) * Smooth((1f - z) * 8f)
                * (.70f + .30f * burst);
            if (light < .023f) continue;
            float reach = (near ? .68f : mid ? .48f : .23f) * (.27f + .8f * Noise(i + 27));
            Vector2 tip = origin + head * size;
            Vector2 delta = span * size * (d * MathF.Min(.94f, reach * (1f + 1.45f * burst)));
            float length = delta.Length();
            if (length < 1f) continue;
            float angle = MathF.Atan2(delta.Y, delta.X);
            float w = (near ? 4.3f : mid ? 1.67f : .94f) * (.26f + .74f * d)
                * (.35f + .94f * Noise(i + 230)) * (1f + .81f * burst);
            Vector2 at = tip - delta * .5f;
            Color tint = Spectrum[i % Spectrum.Length];
            if (near)
            {
                Vector2 off = new Vector2(-delta.Y, delta.X) * (w / length);
                Patch(Needle, at - off * 1.61f, length * .5f, w, Violet * (.74f * light), angle);
                Patch(Needle, at + off, length * .5f, w * 1.3f, Aqua * (.67f * light), angle);
                Patch(Glow, tip, w * 11f, w * 7f, tint * (.36f * light), angle);
            }
            if (mid)
                Patch(Needle, at, length * .5f, MathF.Max(1.5f, 3.6f * w), tint * (.25f * light), angle);
            Patch(Needle, at, length * .5f, MathF.Max(.96f, w), tint * light, angle);
            if (mid && d > .06f)
                Line(at, tip, MathF.Max(.91f, w * .43f), Pearl * (.84f * light));
            if (i % 21 == 1) Star(tip, 1.5f + z * 4.9f, Aqua * light);
        }
    }

    private static void Fracture(Vector2 center, float span, float power)
    {
        if (power < .01f || span < 2f) return;
        Patch(Glow, center, span * 1.16f, 64f, Blue * (.81f * power));
        Patch(Glow, center, span, 12f, Aqua * power);
        for (int side = -1; side <= 1; side += 2)
        {
            Vector2 prev = center;
            for (int i = 1; i <= 22; ++i)
            {
                float u = i / 22f;
                float dy = ((Noise(i + side * 74) - .5f) * 11f - 9f * side) * u;
                Vector2 next = center + new Vector2(span * u * side, dy);
                Line(prev, next, 11f, Blue * (.3f * power));
                Line(prev, next, 4f, Aqua * (.73f * power));
                Line(prev, next, 1.55f, Pearl * power);
                if (i % 6 == 3)
                {
                    Vector2 fork = next + new Vector2(side * 15f, -3f);
                    Line(next, fork, 1.1f, Aqua * power);
                    Line(fork, next + new Vector2(side * span * .15f, side * (i == 9 ? 26f : -18f)),
                        1f, Pearl * (.64f * power));
                }
                prev = next;
            }
        }
    }

    private static void Boundary(Vector2 center, Vector2 size, float t, float opacity)
    {
        if (opacity <= .01f) return;
        Vector2 prev = default;
        for (int i = 0; i <= 108; ++i)
        {
            float a = MathF.Tau * i / 108f;
            float ripple = .012f * MathF.Sin(7f * a + t) + .009f * MathF.Cos(17f * a - t);
            Vector2 next = center + Ray(a) * size * (1f + ripple);
            if (i > 0)
            {
                Line(prev, next, 12f, Blue * (.38f * opacity));
                Line(prev, next, 3.2f, Aqua * (.54f * opacity));
                Line(prev, next, 1.3f, Pearl * opacity);
            }
            prev = next;
        }
    }

    internal static void Field(Vector2 center, float radius, float seconds, bool duel=false, bool relay=false)
    {
        if (radius <= 0f || seconds < 0f || seconds >= End) return;
        EnsureAtlas();
        float t = seconds, back = MathF.Max(0f, t - Stop);
        float close = Smooth(back / (End - Stop));
        float u = MathF.Min(1f, t / ExpandedAt);
        float opened = 1f - (1f - u) * (1f - u) * (1f - u);
        float baseRadius = MathF.Min(FootRadius, radius);
        Vector2 size = new((baseRadius + (radius - baseRadius) * opened) * (1f - close * close),
            (.21f * baseRadius + (radius - .21f * baseRadius) * opened) * (1f - close) * (1f - .88f * close));
        // The expanding rim crosses the unmodified world first. No sky,
        // star field or full-screen shade is drawn during the first 14 ticks.
        if (t < ExpandedAt)
        {
            Boundary(center, size, t * 7f, .96f);
            Boundary(center, size * (.93f - .10f * u), t * 10f, .47f * (1f - u));
            for (int i = 0; i < 68; ++i)
            {
                Vector2 d = Ray((i + Noise(i + 116)) * (MathF.Tau / 68f)) * size;
                Vector2 a = center + d * (.59f + .38f * Noise(i + 316));
                Vector2 b = center + d;
                float power = Smooth(u * 9f) * (1f - u);
                Line(a, b, 3.2f, Blue * (.36f * power));
                Line(a, b, 1f, Pearl * (.81f * power));
            }
            Patch(Glow, center, 130f + size.X * .31f, 11f, Aqua * (.75f * (1f - u)));
            return;
        }

        float sinceOpen = t - ExpandedAt;
        Vector2 horizon = center - Vector2.UnitY * (.31f * radius);
        Vector2 origin = Vector2.Lerp(center, horizon, Smooth(back / .43f));
        if (size.Y > .6f)
        {
            float y = MathF.Max(-.43f, (horizon.Y - origin.Y) / size.Y);
            float intensity = (relay ? 1f : Smooth((sinceOpen + 1f / 60f) / .09f)) * (1f - Smooth((back - .33f) / .23f));
            float burst = Smooth(sinceOpen / .17f) * (1f - Smooth((sinceOpen - .29f) / .59f));
            float time = MathF.Min(sinceOpen, Stop - ExpandedAt) + .47f * Smooth((sinceOpen - .068f) / .34f)
                - back * (1f + back * 3.2f);
            float stars = Smooth(sinceOpen / .13f) * intensity;
            // Suppress the scarlet skyline inside the expanding field,
            // preserving just enough of the lit bridge to judge landing.
            if (duel)
                Main.spriteBatch.Draw(atlas, origin, Sky, Color.White * (.9f * intensity), 0f,
                    new Vector2(192f, 192f), size / 190f, SpriteEffects.None, 0f);
            Main.spriteBatch.Draw(atlas, origin, Sky, Color.White * intensity, 0f,
                new Vector2(192f, 192f), size / 190f, SpriteEffects.None, 0f);
            Galaxy(origin, size, y, time, stars);
            Rush(origin, size, y, time, burst, stars);
            float edge = back > 0f ? Smooth(back / .1f) * (1f - Smooth((back - .39f) / .16f))
                : .96f * (1f - Smooth(sinceOpen / .095f));
            Boundary(origin, size, t * 7f, edge);
            if (burst > 0f)
            {
                Vector2 focus = origin + Vector2.UnitY * (y * size.Y);
                Patch(Glow, focus, size.X, size.Y * .19f, Aqua * (.6f * burst));
                Fracture(focus, size.X * (.57f + .34f * burst), burst);
            }
        }
        if (sinceOpen < .33f)
        {
            float cut = Smooth(sinceOpen / .061f) * (1f - Smooth((sinceOpen - .1f) / .23f));
            Fracture(center - Vector2.UnitY * 95f, radius * .87f * Smooth(sinceOpen / .112f), cut);
        }
        if (back > .28f)
        {
            float light = Smooth((back - .28f) / .16f) * (1f - Smooth((back - .51f) / .09f));
            float length = radius * .45f * (1f - Smooth((back - .34f) / .22f));
            Patch(Glow, horizon, length + 18f, 9f, Aqua * (.82f * light));
            Bar(horizon, 2f * length, 1.8f, 0f, Pearl * light);
            Star(horizon, 14f * light, Pearl * light);
        }
    }

    internal static void Frozen(Vector2 center, Vector2 size, float seconds, bool arrow)
    {
        EnsureAtlas();
        float gleam = .78f + .14f * MathF.Sin(seconds * 3.1f);
        Vector2 half = arrow ? new Vector2(18f, 8f) : size * .5f + new Vector2(4f, 3f);
        if (arrow)
        {
            // A dark keyline keeps the stationary practice arrow legible on bark.
            Bar(center, 26f, 4f, 0f, new Color(8, 24, 57) * .84f);
            Bar(center, 23f, 1.4f, 0f, new Color(237, 254, 255));
        }
        for (int side = -1; side <= 1; side += 2)
        for (int row = -1; row <= 1; row += 2)
        {
            Vector2 a = center + new Vector2(side * (half.X - 8f), row * half.Y);
            Vector2 b = center + new Vector2(side * (half.X - 3f), row * (half.Y - 1f));
            Vector2 c = center + new Vector2(side * half.X, row * (half.Y - 6f));
            Line(a, b, 3f, Blue * .55f);
            Line(b, c, 3f, Blue * .55f);
            Line(a, b, 1.2f, new Color(193, 243, 255));
            Line(b, c, 1.2f, new Color(139, 225, 255));
            if (side == row) Star(b, 3.8f, Pearl * gleam);
            if (arrow)
            {
                Vector2 fin = center + new Vector2(side > 0 ? 7f : -13f, row * 3.5f);
                Vector2 tip = center + Vector2.UnitX * (side > 0 ? 13f : -8f);
                Line(fin, tip, 2f, new Color(158, 242, 255));
            }
        }
        Vector2 top = center - Vector2.UnitY * (half.Y + 3f);
        Bar(top, 3.5f, 3.5f, MathF.PI * .25f,
            Color.Lerp(new Color(76, 184, 253), Color.White, gleam));
    }

    internal static void Shatter(Vector2 pos, float seconds)
    {
        if (seconds < 0f || seconds >= .60f) return;
        EnsureAtlas();
        float q = seconds / .60f, fade = 1f - q;
        Patch(Glow, pos, 27f, 14f, Blue * (fade * fade));
        for (int i = 0; i < 21; ++i)
        {
            float d = (5f + 27f * Noise(i + 44)) * (1f - fade * fade * fade);
            Vector2 p = pos + Ray(Noise(29 * i) * MathF.Tau) * d - Vector2.UnitY * (16f * q);
            float r = (1.5f + 2.2f * Noise(i + 40)) * fade;
            if (i % 5 == 0) Star(p, r * 1.85f, Pearl * fade);
            else Bar(p, r, r, q * MathF.PI, (i % 3 == 0 ? new Color(255, 193, 91, 0) : Aqua) * fade);
        }
    }
}
