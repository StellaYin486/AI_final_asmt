using System;

namespace FocusProbe;

// One authority for time, hit shapes, locked targets and phase changes.
// All time in unpaused world ticks. No view, network, Terraria or audio dependency.
internal enum DuelBeat { Arrival, Dismantle, Cleave, WorldCut, Shrine, Barrage, Furnace, Victory, Defeat }

internal sealed class DuelRules
{
    internal const int Health=72_000, HighHealth=1_125_000;
    internal const int CutLock=40, CutHit=104, FireLock=47, FireLaunch=115, FireHit=137;
    internal const int CutHalfWidth=29, FireRadius=98;
    internal DuelBeat Beat {get; private set;} = DuelBeat.Arrival;
    internal int Age {get;private set;}
    internal int Clock {get;private set;}
    internal int Cycle {get;private set;}
    internal bool Second {get;private set;}
    internal int SinceShrine {get;private set;}=-1;
    internal float TargetX {get;private set;}
    internal float TargetY {get;private set;}
    internal float Slope => (Cycle&1)==0 ? .52f : -.52f;
    internal bool Ended=>Beat is DuelBeat.Victory or DuelBeat.Defeat;
    internal bool Special=>Beat is DuelBeat.WorldCut or DuelBeat.Furnace;
    internal bool Locked=>Beat switch
    {
        DuelBeat.WorldCut=>Age>=CutLock && Age<CutHit,
        DuelBeat.Furnace=>Age>=FireLock && Age<FireHit,
        _=>false
    };
    internal bool Targeting=>Beat switch
    {
        DuelBeat.WorldCut=>Age<CutLock,
        DuelBeat.Furnace=>Age<FireLock,
        _=>false
    };
    internal int Countdown=>Locked ? (Beat==DuelBeat.WorldCut?CutHit:FireHit)-Age : 0;
    internal bool Impact=>Beat==DuelBeat.WorldCut && Age==CutHit || Beat==DuelBeat.Furnace && Age==FireHit;
    internal bool LockNow=>Beat==DuelBeat.WorldCut && Age==CutLock || Beat==DuelBeat.Furnace && Age==FireLock;
    internal int Duration=>Beat switch
    {
        DuelBeat.Arrival=>93,
        DuelBeat.Dismantle=>123,
        DuelBeat.Cleave=>108,
        DuelBeat.WorldCut=>155,
        DuelBeat.Shrine=>128,
        DuelBeat.Barrage=>161,
        DuelBeat.Furnace=>207,
        _=>int.MaxValue
    };
    // Once the volley or dash has committed, finish it. A very damaging attack
    // can advance phase two but can never be capped by the stage transition.
    private DuelBeat Next()
    {
        if (!Second && (enshrine || Beat==DuelBeat.WorldCut) && Beat!=DuelBeat.Arrival)
            return DuelBeat.Shrine;
        return Beat switch {
            DuelBeat.Arrival=>DuelBeat.Dismantle,
            DuelBeat.Dismantle=>DuelBeat.Cleave,
            DuelBeat.Cleave=>DuelBeat.WorldCut,
            DuelBeat.Shrine=>DuelBeat.Barrage,
            DuelBeat.Barrage=>DuelBeat.Furnace,
            DuelBeat.Furnace=>DuelBeat.Cleave,
            _=>DuelBeat.Barrage
        };
    }
    private bool enshrine;
    private void Change(DuelBeat next)
    {
        Beat=next;
        Age=0;
        if (Beat==DuelBeat.Shrine){ Second=true; SinceShrine=0; }
        if (Beat==DuelBeat.Furnace) Cycle++;
    }
    internal void BreakStance()
    {
        if(Ended || Locked || Beat==DuelBeat.Shrine)return;
        // Resolve a successful launch from its actual landing point. Never
        // snap back to a stale approach vector after the final hit.
        Change(Second?DuelBeat.Barrage:enshrine?DuelBeat.Shrine:DuelBeat.Dismantle);
    }
    internal void End(bool victory)
    {
        if (!Ended) Change(victory?DuelBeat.Victory:DuelBeat.Defeat);
    }
    // False suppresses every event as well as the clock. A suspended exact-hit
    // frame can never deal damage again on a second call.
    internal bool Step(bool held,int life,int maximum,float x,float y)
    {
        if (!Ended && life<=0)End(true);
        if(Ended){Age=Math.Min(600,Age+1);return false;}
        if (held) return false;
        Clock++;
        if (SinceShrine>=0)SinceShrine++;
        if ((long)life*5<=3L*maximum)enshrine=true;
        if (Age==Duration)Change(Next());
        Age++;
        if(Targeting || LockNow){TargetX=x; TargetY=y;}
        return true;
    }
    // x - slope*y is a linear functional on the player AABB. Its support
    // radius gives the exact interval overlap, not a centre-only shortcut.
    internal bool Contact(float x,float y,float halfWidth,float halfHeight)
    {
        if(!Impact)return false;
        if(Beat==DuelBeat.WorldCut)
            return MathF.Abs(x-TargetX-Slope*(y-TargetY))<=CutHalfWidth+halfWidth+MathF.Abs(Slope)*halfHeight;
        float dx=MathF.Max(0,MathF.Abs(x-TargetX)-halfWidth);
        float dy=MathF.Max(0,MathF.Abs(y-TargetY)-halfHeight);
        return dx*dx+dy*dy<=FireRadius*FireRadius;
    }
}
