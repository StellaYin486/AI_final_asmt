using System;
using System.IO;
using System.Collections.Concurrent;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using Microsoft.Xna.Framework;
using Terraria;
using FocusProbe;

namespace FocusBench;

// This code is only compiled into the disposable FocusBench test harness.
// The recorder accepts exclusively in-game rendered pixels and audio cue names
// from a scripted test. There is no desktop, webcam or microphone capture.
public sealed partial class TestSession
{
    private FocusSystem filmGame;
    private StreamWriter timeline;
    private FileStream replayStream;
    private BlockingCollection<Color[]> free, recorded;
    private Task writer;
    private int filmWidth,filmHeight;
    // The GPU is accessed only on the main thread. A small pool of frames
    // absorbs disk latency without allocating or reordering captured frames.
    private void WriteFrames()
    {
        foreach(var frame in recorded.GetConsumingEnumerable())
        {
            replayStream.Write(MemoryMarshal.AsBytes(frame.AsSpan()));
            free.Add(frame);
        }
    }
    private int nextTick, filmed;
    private bool FilmFlag => mode=="gesture-test" && !ManualRange &&
        Environment.GetEnvironmentVariable("FOCUS_FILM")=="1";
    private void StartFilm(FocusSystem game)
    {
        if (!FilmFlag || !IsTest || Main.worldName!=TestName) return;
        string name=Path.Combine(Main.SavePath,"combat");
        var pp=Main.instance.GraphicsDevice.PresentationParameters;
        int w=pp.BackBufferWidth,h=pp.BackBufferHeight;
        if(w*h>2100000)throw new InvalidOperationException("Use the standard test resolution to film.");
        if (new DriveInfo(Main.SavePath).AvailableFreeSpace<8L*1024*1024*1024)
            throw new IOException("Recording needs at least 8 GiB free.");
        filmWidth=w;filmHeight=h;
        free=new(10);recorded=new(10);
        for(int i=0;i<10;i++)free.Add(new Color[w*h]);
        timeline=new StreamWriter(new FileStream(name+".csv",FileMode.CreateNew,FileAccess.Write)){AutoFlush=true};
        timeline.WriteLine($"size,{w},{h}");
        replayStream=new FileStream(name+".rgba",FileMode.CreateNew,FileAccess.Write,FileShare.Read,1<<20,FileOptions.SequentialScan);
        writer=Task.Run(WriteFrames);
        filmGame=game;
        filmGame.CuePlayed+=FilmSound;
        nextTick=game.BattleClock+1;
        Log($"In-engine film enabled {w}x{h}.");
    }
    private void FilmSound(string id,float gain,float pan,float pitch)
    {
        if(timeline!=null) timeline.WriteLine(FormattableString.Invariant($"audio,{filmGame.BattleClock},{id},{gain:R},{pan:R},{pitch:R}"));
    }
    private void FilmAfterDraw()
    {
        if(replayStream==null || filmGame==null || filmGame.BattleClock<nextTick)return;
        int tick=filmGame.BattleClock;
        if(tick>3700)throw new InvalidOperationException("Test film out of bounds");
        var gpu=Main.instance.GraphicsDevice;
        if(gpu.PresentationParameters.BackBufferWidth!=filmWidth || gpu.PresentationParameters.BackBufferHeight!=filmHeight)
            throw new InvalidOperationException("Resolution changed during test");
        if(!free.TryTake(out Color[] frame,1500))
        {
            if(writer.IsFaulted)writer.GetAwaiter().GetResult();
            throw new IOException("Capture storage stalled. Run without recording.");
        }
        gpu.GetBackBufferData(frame);
        recorded.Add(frame);
        timeline.WriteLine($"video,{tick},{filmed++},{attempt},{stage},{filmGame.PracticeStage},{filmGame.LiveSkill},{filmGame.MeleeStage},{filmGame.MeleeChain},{filmGame.MeleeFrame},{filmGame.VoidTicks}");
        while(nextTick<=tick)nextTick+=2;
    }
    private void EndFilm()
    {
        if (filmGame!=null)filmGame.CuePlayed-=FilmSound;
        try
        {
            recorded?.CompleteAdding();
            writer?.GetAwaiter().GetResult();
        }
        finally
        {
            writer=null;
            free?.Dispose();free=null;
            recorded?.Dispose();recorded=null;
            replayStream?.Dispose();replayStream=null;
            timeline?.Dispose();timeline=null;
            filmGame=null;
        }
    }
}
