using System;
using System.IO;
using System.IO.Compression;
using System.Collections.Concurrent;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using Microsoft.Xna.Framework;
using Terraria;
using Terraria.ID;
using FocusProbe;

namespace FocusBench;

// Opt-in, isolated client only. Read the game back buffer, never a desktop
// surface, the camera, or an audio device. No new files on normal play.
public sealed partial class TestSession
{
    private readonly record struct CourseFrame(Color[] Rgba, long Millis, int Tick,
        string State, string Skill, int Shots, int Axis, int VoidTick);
    private BlockingCollection<CourseFrame> courseQueue;
    private ConcurrentQueue<Color[]> courseFree;
    private Task courseWriter;
    private FocusSystem courseGame;
    private bool courseManual;
    private int courseWidth, courseHeight, courseCount, courseDrops, courseDraws;
    private long courseUntil, courseNext;
    private static long CourseNow => DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();

    private void StartCourse(FocusSystem f)
    {
        var name=Environment.GetEnvironmentVariable("FOCUS_COURSE");
        courseManual=ManualRange && mode=="gesture-range" && name=="film";
        bool auto=!ManualRange && mode=="gesture-test" && name=="proof";
        if ((!courseManual && !auto) || !IsTest || Main.gameMenu || Main.worldName!=TestName ||
            Main.netMode!=NetmodeID.SinglePlayer || courseWriter!=null) return;
        // A private marker is created by the same launcher after the model loads.
        if(!File.Exists(Path.Combine(Main.SavePath,"course.jsonl")))return;
        var pp=Main.instance.GraphicsDevice.PresentationParameters;
        courseWidth=pp.BackBufferWidth;courseHeight=pp.BackBufferHeight;
        if(courseWidth<=0 || courseHeight<=0 || courseWidth*courseHeight>2100000 ||
            new DriveInfo(Main.SavePath).AvailableFreeSpace < 10L*1024*1024*1024) {
            Log("Course capture unavailable due to resolution or disk space.");
            return;
        }
        courseGame=f;
        courseQueue=new(8);
        courseFree=new();
        for(int i=0;i<8;++i)courseFree.Enqueue(new Color[courseWidth*courseHeight]);
        var folder=Main.SavePath;
        courseWriter=Task.Run(()=>WriteCourse(folder));
        Main.OnPostDraw+=CoursePostDraw;
        Log($"Course capture armed {courseWidth}x{courseHeight} manual={courseManual}");
    }

    private void WriteCourse(string folder)
    {
        using var frames=new FileStream(Path.Combine(folder,"course.frames"),FileMode.CreateNew,
            FileAccess.Write,FileShare.Read,1<<18,FileOptions.SequentialScan);
        using var info=new StreamWriter(new FileStream(Path.Combine(folder,"course-video.csv"),
            FileMode.CreateNew,FileAccess.Write,FileShare.Read)){AutoFlush=true};
        info.WriteLine($"size,{courseWidth},{courseHeight},{(courseManual?"live":"replay")}");
        foreach(var p in courseQueue.GetConsumingEnumerable()) {
            long pos=frames.Position;
            using(var z=new ZLibStream(frames,CompressionLevel.Fastest,true))
                z.Write(MemoryMarshal.AsBytes(p.Rgba.AsSpan()));
            frames.Flush();
            info.WriteLine($"{p.Millis},{pos},{frames.Position-pos},{p.Tick},{p.State},{p.Skill},{p.Shots},{p.Axis},{p.VoidTick}");
            courseFree.Enqueue(p.Rgba);
        }
    }

    private void CoursePostDraw(GameTime time)
    {
        if(courseWriter==null)return;
        try {
            if (courseWriter.IsFaulted || !IsTest || Main.gameMenu ||
                Main.netMode!=NetmodeID.SinglePlayer || Main.worldName!=TestName ||
                courseCount>=3600 || !courseGame.LivePracticeEnabled) {EndCourse();return;}
            if(!Main.instance.IsActive || Main.playerInventory || Main.drawingPlayerChat) return;
            long now=CourseNow;
            string state=courseGame.PracticeStage;
            // Capture from G through the effect. Ignore the long idle gaps
            // between manual exercises. Scripted proofs retain the full match.
            if(state!="Idle" || courseGame.VoidTicks>=0)courseUntil=now+2400;
            if((courseManual && now>courseUntil) || now<courseNext) return;
            if(++courseDraws%90==0 && new DriveInfo(Main.SavePath).AvailableFreeSpace<3L*1024*1024*1024){
                EndCourse();return;
            }
            var gpu=Main.instance.GraphicsDevice;
            if (gpu.PresentationParameters.BackBufferWidth!=courseWidth ||
                gpu.PresentationParameters.BackBufferHeight!=courseHeight) {EndCourse();return;}
            if(!courseFree.TryDequeue(out var pixels)){++courseDrops;return;}
            gpu.GetBackBufferData(pixels);
            // Separate writer and bounded queue avoid stalling live recognition.
            courseQueue.Add(new CourseFrame(pixels,now,courseGame.BattleClock,state,
                courseGame.LiveSkill,courseGame.PracticeShots,Math.Sign(courseGame.PracticeAxis),
                courseGame.VoidTicks));
            ++courseCount;
            courseNext=now+30;
        } catch(Exception ex) {
            Log("Course recording stopped: "+ex.Message);
            EndCourse();
        }
    }
    private void EndCourse()
    {
        if(courseWriter==null)return;
        Main.OnPostDraw-=CoursePostDraw;
        try {
            courseQueue.CompleteAdding();
            courseWriter.GetAwaiter().GetResult();
            Log($"Course capture closed frames={courseCount} skipped={courseDrops}");
        } catch (Exception err) {
            Log("Course frame writer: "+err.Message);
        } finally {
            courseWriter=null;
            courseQueue.Dispose();courseQueue=null;
            courseFree=null;courseGame=null;
        }
    }
    public override void OnWorldUnload() => EndCourse();
}
