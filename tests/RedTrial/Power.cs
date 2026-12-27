using System.Numerics;
using FocusProbe;
internal static partial class Program
{
    private static void PowerCases()
    {
        var half = new Vector2(2f,2f);
        foreach (var d in new[]{Vector2.UnitX, -Vector2.UnitX, Vector2.UnitY, -Vector2.UnitY,
                   Vector2.Normalize(new Vector2(3,-4)), Vector2.Normalize(new Vector2(-1,-1))})
        {
            Vector2 o = new Vector2(2500,2100);
            var p=new PurpleFlight(o,d,PurpleFlight.FullMs);
            var broad=new Vector2(-d.Y,d.X);
            int heart=0, edge=0, rift=0, seen=0;
            for (int k=0;k<PurpleFlight.Lifetime;k++,p.Step())
            {
                VioletZone z=p.Strikes.Zone(p,o+d*250,half);
                if (p.Strikes.Claim(1,k,z))
                {
                    if (++seen == 1) Check(z == VioletZone.Heart);
                    if (z==VioletZone.Heart) heart++;
                    if (z==VioletZone.Rift) rift++;
                }
                var side=p.Strikes.Zone(p,o+d*250+broad*36,half);
                if (p.Strikes.Claim(2,k,side)) { Check(side==VioletZone.Edge); edge++; }
                Check(p.Strikes.Zone(p,o+d*250+broad*55,half) == VioletZone.Miss);
            }
            Check(heart==1 && edge==1 && rift>=1);
            Check(p.Strikes.Zone(p,o+d*250,half)==VioletZone.Miss);
        }
        Passed("six aim directions, true heart priority, separate rim, live fissure, closed fissure");
        var a=new VioletStrikes();
        Check(a.Claim(4,0,VioletZone.Edge));
        Check(a.Claim(4,1,VioletZone.Heart) && !a.Claim(4,2,VioletZone.Heart));
        Check(!a.Claim(4,12,VioletZone.Rift) && a.Claim(4,13,VioletZone.Rift));
        Check(!a.Claim(4,100,VioletZone.Heart) && a.Claim(5,100,VioletZone.Heart));
        Passed("a graze cannot swallow the heart, shared owner avoids multi-part repeats");
        var small=new PurpleFlight(Vector2.Zero,Vector2.UnitX,PurpleFlight.FullMs-1);
        Check(small.Strikes.Zone(small,new Vector2(-30,0),half)==VioletZone.Small);
        Check(small.Strikes.Zone(small,new Vector2(-38,0),half)==VioletZone.Miss);
        Check(StrikeRules.Damage(VioletZone.Small,small.Ratio)<StrikeRules.PurpleEdge);
        Check(StrikeRules.Damage(VioletZone.Heart,1)==999999);
        Check(StrikeRules.GapSquared(Vector2.Zero,new Vector2(5,5),new Vector2(9,9),half)==8);
        Check(StrikeRules.GapSquared(Vector2.Zero,new Vector2(5,5),new Vector2(4,1),half)==0);
        Passed("early release, point blank and corner grazing");
    }
}
