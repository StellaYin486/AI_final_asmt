using System;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;

namespace FocusProbe;

// Everything is drawn in the current premultiplied Game layer. Inputs are
// camera-relative world pixels, and time comes from the simulation, never Draw.
internal static class PurpleVisuals
{
    private const float HeldRadius = 20.5f;
    private static readonly Color Violet = new(151, 53, 255, 0);
    private static readonly Color Lilac = new(218, 169, 255, 0);
    private static readonly Color Ice = new(68, 157, 255, 0);
    private static readonly Color Rose = new(255, 47, 98, 0);
    private static readonly Color White = new(255, 239, 255, 0);

    // One 256² atlas for the three shaded spheres, soft light and line texel.
    // Each cell has a transparent gutter for linear filtering at arbitrary zoom.
    private static readonly Rectangle Purple = new(0, 0, 128, 128);
    private static readonly Rectangle Red = new(128, 0, 128, 128);
    private static readonly Rectangle Blue = new(0, 128, 128, 128);
    private static readonly Rectangle Soft = new(128, 128, 128, 128);
    private static readonly Rectangle Pixel = new(192, 192, 1, 1);
    private static readonly Vector2 Origin = new(64f, 64f);
    private static readonly Vector2 Half = new(.5f, .5f);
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

    private static Color Shade(float r, Color hot, Color deep, Color rim)
    {
        if (r >= 1f) return Color.Transparent;
        Color c = r < .3f ? Color.Lerp(Color.White, hot, Smooth((r - .065f) / .235f))
            : r < .59f ? Color.Lerp(hot, deep, Smooth((r - .3f) / .29f))
            : r < .92f ? Color.Lerp(deep, rim, Smooth((r - .59f) / .33f))
            : Color.Lerp(rim, Color.White, Smooth((r - .92f) / .08f));
        return c * Smooth((1f - r) * 34f);
    }

    private static void EnsureAtlas()
    {
        if (atlas != null && !atlas.IsDisposed) return;
        var pixels = new Color[256 * 256];
        for (int y = 0; y < 128; ++y)
        for (int x = 0; x < 128; ++x)
        {
            float u = (x - 63.5f) / 62f, v = (y - 63.5f) / 62f;
            float r = MathF.Sqrt(u * u + v * v);
            int i = x + 256 * y;
            pixels[i] = Shade(r, new Color(199, 79, 255), new Color(54, 6, 133), new Color(146, 60, 254));
            pixels[i + 128] = Shade(r, new Color(255, 79, 102), new Color(136, 0, 36), new Color(255, 61, 74));
            pixels[i + 32768] = Shade(r, new Color(73, 171, 255), new Color(3, 42, 150), new Color(27, 153, 255));
            float a = Math.Clamp((1f - r * r) * 1.002f, 0f, 1f);
            pixels[i + 32896] = Color.White * (a * a * a);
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

    private static Vector2 Perp(Vector2 v) => new(-v.Y, v.X);
    private static Vector2 Polar(float a, float r) => new(MathF.Cos(a) * r, MathF.Sin(a) * r);

    private static void Sprite(Rectangle source, Vector2 at, float rx, float ry, Color tint, float angle = 0f)
        => Main.spriteBatch.Draw(atlas, at, source, tint, angle, Origin,
            new Vector2(rx / 62f, ry / 62f), SpriteEffects.None, 0f);

    private static void Bar(Vector2 center, float width, float height, float angle, Color color)
        => Main.spriteBatch.Draw(atlas, center, Pixel, color, angle, Half,
            new Vector2(width, height), SpriteEffects.None, 0f);

    private static void Line(Vector2 a, Vector2 b, float width, Color color)
    {
        Vector2 delta = b - a;
        Bar((a + b) * .5f, delta.Length() + .7f, width, MathF.Atan2(delta.Y, delta.X), color);
    }

    private static void Star(Vector2 center, float r, Color color)
    {
        Sprite(Soft, center, r, r, color * .52f);
        Bar(center, r * 2f, 1.45f, 0f, color);
        Bar(center, r * 1.25f, 1.15f, MathF.PI / 2f, color);
    }

    private static void Arc(Vector2 center, Vector2 axis, float rx, float ry,
        float start, float sweep, int count, float width, Color color)
    {
        Vector2 x = axis * rx, y = Perp(axis) * ry;
        Vector2 prev = center + x * MathF.Cos(start) + y * MathF.Sin(start);
        for (int i = 1; i <= count; ++i)
        {
            float a = start + sweep * i / count;
            Vector2 next = center + x * MathF.Cos(a) + y * MathF.Sin(a);
            Line(prev, next, width, color);
            prev = next;
        }
    }

    private static void Sphere(Vector2 center, float r, float t, Rectangle source, Color tint, float alpha)
    {
        Sprite(Soft, center, r * 2.85f, r * 2.65f, tint * (.61f * alpha));
        Sprite(Soft, center, r * 1.75f, r * 1.75f, tint * alpha);
        Sprite(source, center, r, r, Color.White * alpha);
        // Broken, counter-rotating plasma bands leave the darker mantle visible.
        for (int i = 0; i < 7; ++i)
        {
            float angle = 2.4f * i + t * (i % 2 == 0 ? 1.31f : -1.56f);
            float rad = r * (.63f + .42f * Noise(i + 10));
            Arc(center, Vector2.UnitX, rad, rad * .97f, angle, .58f + Noise(i + 14), 6,
                MathF.Max(.9f, r * .028f), (i % 3 == 0 ? White : tint) * (alpha * .51f));
        }
        Sprite(Soft, center, r * .64f, r * .64f, White * (.52f * alpha));
        Star(center, r * (.44f + .07f * MathF.Sin(12f * t)), White * alpha);
    }

    internal static void Charge(Vector2 center, Vector2 direction, float seconds, float progress)
    {
        EnsureAtlas();
        float fusion = Smooth(progress), t = seconds;
        float phi = .95f + fusion * 2.55f;
        Vector2 across = Perp(direction);
        float seed = 1f - Smooth((progress - .67f) / .28f);
        if (seed > 0f)
        {
            // Opposite spirals. Tuck the back half in slightly near the player.
            for (int side = -1; side <= 1; side += 2)
            {
                Color hue = side > 0 ? Ice : Rose;
                float spread = 1f - fusion;
                float x = side * 41f * MathF.Cos(phi);
                Vector2 orb = center + (direction * (x < 0f ? x * .72f : x)
                    + across * (side * 38f * MathF.Sin(phi))) * spread;
                for (int j = 0; j < 2; j++)
                {
                    Vector2 prev = orb;
                    for (int k = 1; k <= 12; k++)
                    {
                        float u = k / 12f, a = phi - 1.32f * u;
                        float along = side * MathF.Cos(a) * (41f + 5f * j);
                        Vector2 next = center + (spread + .48f * u) *
                            (direction * (along < 0 ? along * .72f : along)
                                + across * (side * MathF.Sin(a) * (38f + 5f * j)));
                        Line(prev, next, j == 0 ? 3.2f : 1.1f, hue * ((1f - u) * seed * .8f));
                        prev = next;
                    }
                }
                for (int i = 0; i < 16; ++i)
                {
                    float q = Noise(i + 43) - t * 1.14f;
                    q -= MathF.Floor(q);
                    Vector2 offset = Polar(phi + i * 3f + t * 1.45f, 14f + 28f * q);
                    Line(orb + offset, orb + offset * .83f, 1.35f, hue * (seed * (1f - q)));
                }
                Sphere(orb, 10f + 4f * fusion, t, side > 0 ? Blue : Red, hue, seed);
            }
        }
        float core = Smooth((progress - .46f) / .53f);
        if (core < .01f) return;
        float r = HeldRadius * core;
        float pulse = Smooth((progress - .74f) / .24f) * (1f - Smooth((seconds - .62f) / .19f));
        Sprite(Soft, center, 74f, 8f, Lilac * pulse);
        Sphere(center, r, t, Purple, Violet, core);
        Particles(center, direction, r, t, core, false);
        if (progress >= 1f) Lightning(center, r, t, core, true);
        Vector2 axis = Polar(-.35f, 1f);
        for (int i = 0; i < 2; ++i)
            Arc(center, axis, r * 1.52f, r * .56f, t * 3.1f + MathF.PI * i, 2.36f,
                14, 1.65f, (i == 0 ? Ice : Rose) * core);
    }

    private static void Particles(Vector2 center, Vector2 direction, float r, float t, float alpha, bool flying)
    {
        int count = flying ? 38 : 21;
        for (int i = 0; i < count; ++i)
        {
            float q = Noise(i + 30) + t * .65f;
            q -= MathF.Floor(q);
            float a = Noise(i + 4) * MathF.Tau + t * 1.25f;
            Vector2 point = center + Polar(a, (1.03f + q * .89f) * r);
            Color color = (i % 5 == 0 ? Ice : i % 7 == 0 ? Rose : Lilac) * ((1f - q) * alpha);
            if (i % 8 == 0) Star(point, 2.5f + 4f * q, color);
            else Line(point, point + Polar(a + 1.57f, 2.3f) - direction * (flying ? 7f : 0f), 1.35f, color);
        }
    }

    private static void Lightning(Vector2 center, float r, float t, float alpha, bool full)
    {
        if (full)
            Arc(center, Vector2.UnitX, r * 1.08f, r * 1.08f, 0f, MathF.Tau, 46, 2f,
                new Color(222, 133, 255) * (.89f * alpha));
        int salt = (int)(t * 12f);
        for (int i = 0; i < (full ? 6 : 3); ++i)
        {
            float angle = i * 2.4f + .7f * t + .2f * Noise(salt + i);
            float sweep = full ? 1.26f : .72f;
            Vector2 prev = center + Polar(angle, r);
            for (int k = 1; k <= 10; ++k)
            {
                float u = k / 10f, a = angle + sweep * u;
                float jag = .1f + Noise(30 * salt + i * 47 + k) * (full ? .43f : .27f);
                Vector2 next = center + Polar(a, r * (1f + MathF.Sin(u * MathF.PI) * jag));
                Line(prev, next, 4.2f, Violet * (.6f * alpha));
                Line(prev, next, 1.35f, Lilac * alpha);
                if (full && k == 5)
                {
                    Vector2 fork = center + Polar(a + .09f, 1.53f * r);
                    Line(next, fork, 1.2f, Lilac * alpha);
                    Line(fork, center + Polar(a + .04f, 1.73f * r), 1.05f, Lilac * (.76f * alpha));
                }
                prev = next;
            }
        }
    }

    private const float Duration = PurpleFlight.FlightTicks / 60f;

    // A fixed grid in world space. Each pair of adjoining edges shares its
    // endpoints, even as individual sections open and close at different times.
    private static void Rift(Vector2 start, Vector2 direction, float age, float radius)
    {
        const int sections = 60;
        const float step = PurpleFlight.Range / (float)sections;
        Vector2 normal = Perp(direction);
        float angle = MathF.Atan2(direction.Y, direction.X);
        float previous = PurpleFlight.Openness(age);
        Vector2 a = start;
        float wa = radius * .16f * previous;
        for (int i = 1; i <= sections; ++i)
        {
            float local = age - Duration * i / sections;
            if (local < 0f && previous <= 0f) break;
            float opening = PurpleFlight.Openness(local);
            float w = radius * opening;
            float x = MathF.Min(i * step, age * PurpleFlight.Range / Duration);
            Vector2 b = start + direction * x + normal * (w * .07f * (Noise(i + 270) - .5f));
            float wb = w * (.116f + Noise(i + 188) * .088f);
            float light = Smooth((previous + opening) * 1.2f);
            if (light > .002f)
            {
                // Three overlapping slices fill the two irregular lips. Their
                // average half width matches the simulation's 0.16 * radius.
                float dx = x - (i - 1) * step;
                Color dark = new Color(15, 4, 39) * (.96f * light);
                for (int j = 0; j < 3; ++j)
                {
                    float u = (j + .5f) / 3f;
                    Bar(a + (b - a) * u, dx / 3f + .35f, 2f * (wa + (wb - wa) * u), angle, dark);
                }
                // Connect both lips at each fixed endpoint, also after the
                // orb vanishes and exposes the far end of the cut.
                if (i == 1 && wa > .25f)
                    Line(a - normal * wa, a + normal * wa, 1.4f, Lilac * light);
                if (i == sections && wb > .25f)
                    Line(b - normal * wb, b + normal * wb, 1.4f, Lilac * light);
                for (int side = -1; side <= 1; side += 2)
                {
                    Vector2 edgeA = a + normal * (side * wa), edgeB = b + normal * (side * wb);
                    Color rim = side == 1 ? new Color(167, 131, 255) : new Color(235, 139, 255);
                    Line(edgeA, edgeB, 4.7f, Violet * (.57f * light));
                    Line(edgeA, edgeB, 1.45f, rim * light);
                    if (i % 5 != (side + 1) || opening <= .12f) continue;
                    Vector2 fork = edgeB + normal * (side * wb) - direction * (step * .65f);
                    Vector2 tip = fork + normal * (side * wb * (.4f + Noise(i)))
                        + direction * (step * .37f);
                    Line(edgeB, fork, 1.65f, Lilac * light);
                    Line(fork, tip, 1.2f, Violet * light);
                    if (local > .42f)
                        Star(edgeB, 3f, Lilac * light);
                }
            }
            a = b;
            wa = wb;
            previous = opening;
        }
    }

    private static void Wake(Vector2 center, Vector2 direction, float distance, float r, float t, float alpha)
    {
        if (distance < 2f) return;
        Vector2 across = Perp(direction);
        float length = MathF.Min(distance, 510f);
        Sprite(Soft, center - direction * (.37f * length), .63f * length, r * 1.6f,
            Violet * (.57f * alpha), MathF.Atan2(direction.Y, direction.X));
        for (int side = -1; side <= 1; side += 2)
        for (int i = 0; i < 4; ++i)
        {
            int id = i * 31 + 100 * (side + 1);
            float far = length * (.5f + .5f * Noise(id + 44));
            float y = side * r * (.32f + .17f * i);
            Color hue = i < 3 ? Violet : side > 0 ? Ice : Rose;
            Vector2 prev = center + across * y;
            for (int j = 1; j <= 9; j++)
            {
                float u = j / 9f;
                float rip = .115f * MathF.Sin(8f * u + i * .42f + t * 9f)
                    + .22f * u * u + .12f * u * (Noise(id + j) - .5f);
                Vector2 b = center - direction * (u * far) + across * (y + side * r * rip);
                float width = r * (.30f - .055f * i) * (1.08f - u);
                Line(prev, b, width, hue * ((1.06f - u) * .69f * alpha));
                prev = b;
            }
        }
        for (int i = 0; i < 34; ++i)
        {
            float f = Noise(i + 103) + t * .82f;
            f -= MathF.Floor(f);
            float y = (i % 2 == 0 ? 1f : -1f) * r * (.35f + Noise(i + 11));
            Vector2 p = center - direction * (f * length) + across * y;
            float trail = MathF.Min(3f + 27f * Noise(i + 97), (1f - f) * length);
            Line(p, p - direction * trail, 1f + Noise(i), Lilac * ((1f - f) * alpha));
        }
    }

    internal static void Flight(Vector2 start, Vector2 direction, float age, float radius, bool full)
    {
        if (age < 0f || age >= Duration + .98f || radius <= 0f) return;
        EnsureAtlas();
        float distance = PurpleFlight.Range * MathF.Min(1f, age / Duration);
        Vector2 center = start + direction * distance;
        float alpha = 1f - Smooth((age - Duration) / .18f);
        if (alpha > 0f) Wake(center, direction, distance, radius, age, alpha);
        Rift(start, direction, age, radius);
        if (alpha <= 0f) return;

        // The contact radius is live on release. Keep the initial envelope
        // visible while the shaded center expands away from the caster's hand.
        float swell = Smooth(age / .16f);
        float envelope = radius * alpha;
        float r = (HeldRadius + (radius - HeldRadius) * swell) * alpha;
        if (swell < 1f)
        {
            Sprite(Soft, center, radius * 1.65f, radius * 1.65f, Violet * (.65f * (1f - swell)));
            Arc(center, Vector2.UnitX, radius, radius, 0f, MathF.Tau, 42, 1.4f,
                Lilac * (.67f * (1f - swell)));
        }
        if (age < .42f)
        {
            float q = age / .42f;
            Vector2 across = Perp(direction);
            for (int i = 0; i < (full ? 3 : 1); ++i)
            {
                float size = (.14f + MathF.Pow(q, .65f)) * (54f - 11f * i);
                Arc(start, across, size, size * .28f, 0f, MathF.Tau, 26, 1.65f,
                    Lilac * (.81f * (1f - q)));
            }
        }
        Sphere(center, r, age + .62f, Purple, Violet, alpha);
        Particles(center, direction, envelope, age, alpha, true);
        Lightning(center, envelope, age, alpha, full);
        if (age > Duration)
            Star(center, radius * 1.24f * (1f - alpha), White * (alpha * 1.18f));
    }
}
