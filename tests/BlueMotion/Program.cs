using System;
using FocusProbe;

static void Expect(BlueMotion m, double x)
{
    if (Math.Abs(m.X - x) > 1e-8 || m.Y != 200)
        throw new Exception($"Expected ({x}, 200), got ({m.X}, {m.Y})");
}

// Test figures are deliberately supplied here, not chosen by the controller.
foreach (int facing in new[] { -1, 1 })
{
    double playerX = 100;
    var m = new BlueMotion(playerX, 200, facing, offset: 15, maxSpeed: 40, staleSeconds: .25);
    double spawn = playerX + facing * 15;
    playerX += 300;
    m.Advance(0, .1);
    Expect(m, spawn);

    m.SetAxis(-1, .1);
    m.SetAxis(.5, .11);
    m.SetAxis(-1, .105);  // late packet
    Expect(m, spawn);
    m.Advance(.11, .1);
    Expect(m, spawn + 2); // direction independent of spawn facing
    m.Advance(.21, .2);   // only .15 s before the command expires
    m.Advance(.41, .1);
    Expect(m, spawn + 5);

    m.SetAxis(-2, .51);
    m.Advance(.51, .1);
    m.SetAxis(0, .61);
    m.Advance(.61, .1);
    Expect(m, spawn + 1);

    m.SetAxis(1, .71);
    m.End();
    m.SetAxis(1, .72);
    m.Advance(.72, .1);
    if (m.Controlled) throw new Exception("Control resumed after End");
    Expect(m, spawn + 1);
}
Console.WriteLine("BlueMotion checks passed.");
