using FocusProbe;
int checks=0;
void Check(bool ok, string detail)
{
    if(!ok)throw new InvalidOperationException(detail);
    checks++;
}
foreach(bool early in new[]{true,false})
{
    var d=new DuelRules();
    int locks=0, hits=0,cuts=0,fire=0, shrine=0;
    var rand=new Random(274);
    for(int t=1;t<=7200;t++)
    {
        int life=early?1000:72000;
        float x=30+t*.01f,y=8;
        if(t%13==1 || d.Impact || d.LockNow){
            var snap=(d.Beat,d.Age,d.Clock,d.TargetX,d.TargetY,d.SinceShrine);
            for(int i=0;i<10;i++)
                Check(!d.Step(true,life,72000,x+5,y+10) && snap==(d.Beat,d.Age,d.Clock,d.TargetX,d.TargetY,d.SinceShrine),"frozen clock changed");
        }
        Check(d.Step(false,life,72000,x,y)&&d.Clock==t,"single step");
        if(d.Beat==DuelBeat.Shrine&&d.Age==1){
            shrine++;Check(!early ? t==480 : t==217,"phase change timing");
        }
        if(d.LockNow){locks++; Check(d.TargetX==x && d.TargetY==y,"acquire final point");}
        if(d.Locked && !d.LockNow)Check(d.TargetX<x && d.Countdown>0,"moved locked point");
        if(!d.Impact){
            Check(!d.Contact(d.TargetX,d.TargetY,10,21),"early contact");continue;
        }
        hits++;Check(hits==locks,"unwarned strike");
        Check(d.Contact(d.TargetX,d.TargetY,10,21),"point blank");
        Check(!d.Contact(d.TargetX+160,d.TargetY,10,21),"outside contact");
        if(d.Beat==DuelBeat.WorldCut)cuts++;else fire++;
        // Invariant under moving the player/view at large world coordinates.
        for(int i=0;i<480;i++)
        {
            float dx=(float)rand.NextDouble()*300-150,dy=(float)rand.NextDouble()*300-150;
            float mx=Math.Max(Math.Abs(dx)-10,0),my=Math.Max(Math.Abs(dy)-21,0);
            float pad=MathF.Abs(dx-d.Slope*dy)-10-21*MathF.Abs(d.Slope);
            bool expected=d.Beat==DuelBeat.WorldCut? pad<=29:Math.Sqrt(mx*mx+my*my)<=98;
            Check(d.Contact(d.TargetX+dx,d.TargetY+dy,10,21)==expected,"shape boundary");
        }
    }
    Check(shrine==1 && cuts>5 && fire>5,"no full cycle");
    d.End(false);d.End(true);
    Check(!d.Step(false,0,72000,0,0) && d.Beat==DuelBeat.Defeat,"loss must be final");
}
var v=new DuelRules();
Check(!v.Step(true,-927999,72000,0,0)&&v.Beat==DuelBeat.Victory,"one shot in void");
Check(DuelRules.HighHealth>999999 && DuelRules.HighHealth<2*999999,"optional pressure setting");
var stance=new DuelRules();
void Until(DuelBeat target, int age)
{
    for(int tick=0;tick<2400;tick++)
    {
        if(stance.Beat==target && stance.Age==age)return;
        stance.Step(false,72000,72000,513.45f,348.675f);
    }
    throw new InvalidOperationException($"State {target} {age} never reached");
}
Until(DuelBeat.Cleave,19);
stance.BreakStance();
Check(stance.Beat==DuelBeat.Dismantle && stance.Age==0,"first pursuit did not interrupt the approach");
foreach(var (stage,lockAge) in new[]{(DuelBeat.WorldCut,DuelRules.CutLock),(DuelBeat.Shrine,54),(DuelBeat.Furnace,DuelRules.FireLock)})
{
    Until(stage,lockAge);
    var mark=(stance.TargetX,stance.TargetY,stance.Age,stance.Clock);
    stance.BreakStance();
    Check(stance.Beat==stage && mark==(stance.TargetX,stance.TargetY,stance.Age,stance.Clock),"pursuit rewrote a committed attack");
}
Until(DuelBeat.Cleave,28);
stance.BreakStance();
Check(stance.Beat==DuelBeat.Barrage && stance.Age==0 && stance.Second,"pursuit lost second phase");
stance.End(true);
stance.BreakStance();
Check(stance.Beat==DuelBeat.Victory,"second pursuit revived defeated boss");
var lower=new DuelRules();
for(int tick=0;tick<125;tick++)lower.Step(false,43_200,72_000,0,0);
lower.BreakStance();
Check(lower.Beat==DuelBeat.Shrine && lower.Second,"60% threshold lost on launch");
Console.WriteLine($"PASS duel {checks} assertions · normal / early phase, warnings, both diagonals, hitboxes, freeze, pursuit, KO, one-shot");
