using System;
using System.Collections.Generic;
using System.IO;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Audio;
using ReLogic.Content;
using Terraria;
using Terraria.ModLoader;

namespace FocusProbe;

// Single-player. All buffers are warmed once, outside the camera and draw paths.
// Dialogue files stay beside the local launcher. They are never included in the tmod.
internal sealed class BattleAudio : IDisposable
{
    private const int MaxEffects=10;
    private readonly Dictionary<string,SoundEffect> clips = new();
    private readonly List<Channel> channels = new();
    private readonly List<SoundEffect> local = new();
    private sealed record Channel(SoundEffectInstance Sound,float Gain,bool Speech,string Id);
    private int talkTicks, age, lastInk=-60, lastBlock=-60, lastPop=-60, lastSwirl=-60;
    private sealed class Sustained
    {
        internal readonly string Id;
        internal readonly string Trace;
        internal float Level,Pan;
        internal bool Failed;
        internal SoundEffectInstance Source;
        internal Sustained(string id) {Id=id; Trace="@"+id;}
        internal void Clear()
        {
            Source?.Stop();
            Source?.Dispose();
            Source=null;
            Level=Pan=0;
        }
    }
    private readonly Sustained whirl=new("Vortex"),charge=new("Static");
    private string pending,currentLine;
    internal event Action<string,float,float,float> Sample;
    private bool unlocked, manualMute;
    private readonly bool silent = Environment.GetEnvironmentVariable("FOCUS_SILENT_TEST")=="1";
    internal int VoiceCount => local.Count;
    internal int Words {get; private set;}
    internal int Starts {get; private set;}
    internal int Failed {get; private set;}
    internal int CastWords {get; private set;}
    internal bool VoiceEnabled {get; private set;} = true;
    internal void ToggleVoice()
    {
        VoiceEnabled=!VoiceEnabled;
        if (!VoiceEnabled) StopVoice();
    }
    private static readonly string[] Effects =
        {"Vacuum","RedShot","RedBreak","Rift","Crush","Frost","Pulse","Heavy","Black","Ink","Glass","Vortex","Static","Step","Signal","Final","Collapse","Surge",
         "Edge","Carve","Knell","DrawSteel","Sever","Ignite","Inferno"};

    internal BattleAudio()
    {
        string path=Environment.GetEnvironmentVariable("FOCUS_VOICE_ROOT");
        var mod=ModContent.GetInstance<FocusProbe>();
        foreach(var id in Effects)
        {
            try { clips[id]=ModContent.Request<SoundEffect>("FocusProbe/Assets/Sounds/"+id,
                AssetRequestMode.ImmediateLoad).Value; }
            catch (Exception ex) { mod.Logger.Warn($"Effect {id} not available ({ex.GetType().Name})"); Failed++; }
        }
        if (!string.IsNullOrWhiteSpace(path) && Directory.Exists(path))
        {
            foreach(var key in new[]{"Red","Purple","Blue","Void"})
            foreach(var action in new[]{"Lock","Cast"})
            {
                string id=key+action;
                string wav=Path.Combine(path,id+".wav");
                try
                {
                    if (!File.Exists(wav) || new FileInfo(wav).Length>1024*1024) continue;
                    using var stream=File.OpenRead(wav);
                    var voice=SoundEffect.FromStream(stream);
                    clips[id]=voice;
                    local.Add(voice);
                }
                catch (Exception ex) { mod.Logger.Warn($"Dialogue {id} unavailable ({ex.GetType().Name})"); Failed++; }
            }
        }
        mod.Logger.Info($"Combat audio: {clips.Count-local.Count} effects, {local.Count} local lines");
    }

    internal void Lock(PracticeSkill skill)
    {
        // A second sign is legal while the domain is already open. Let
        // "Muryōkūsho" finish before speaking the next lock. If the new
        // gesture fires immediately, keep only its release word in the queue.
        string prefix=skill+"Lock";
        if (talkTicks>0 && currentLine?.EndsWith("Cast",StringComparison.Ordinal)==true)
            pending=prefix;
        else
        {
            StopVoice();
            PlayVoice(prefix);
        }
        unlocked = true;
        if (skill!=PracticeSkill.Void)
            Cue("Vacuum",Main.LocalPlayer.Center, .27f, skill==PracticeSkill.Red?.22f:-.03f);
    }

    internal void CancelLock()
    {
        if (!unlocked) return;
        if (currentLine?.EndsWith("Cast",StringComparison.Ordinal)==true)
        {
            unlocked=false;
            pending=null;
        }
        else StopVoice();
        for (int i=channels.Count-1;i>=0;i--)
            if (channels[i].Id=="Vacuum") Drop(i);
    }

    internal void Cast(PracticeSkill skill)
    {
        unlocked=false;
        string word=skill+"Cast";
        // Keep syllables intact on a quick cast without delaying simulation, impact
        // audio or the release animation. An interrupted lock cannot queue a word.
        if (talkTicks>0) pending=word;
        else PlayVoice(word);
    }

    private void StopVoice()
    {
        if (currentLine!=null && talkTicks>0) Sample?.Invoke("@stop",0,0,0);
        pending=null;
        currentLine=null;
        talkTicks=0;
        unlocked=false;
        for (int i=channels.Count-1;i>=0;--i) if (channels[i].Speech) Drop(i);
    }

    private void PlayVoice(string word)
    {
        if (!VoiceEnabled || !clips.TryGetValue(word,out var sound)) return;
        bool cast=word.EndsWith("Cast",StringComparison.Ordinal);
        currentLine=word;
        talkTicks=(int)Math.Ceiling(sound.Duration.TotalSeconds*60)+2;
        Words++;
        if (cast) CastWords++;
        Start(word, sound,cast?.88f:.79f,0,0,true);
    }

    private void Drop(int i)
    {
        var v=channels[i].Sound;
        v.Stop();
        v.Dispose();
        channels.RemoveAt(i);
    }

    internal void Cue(string id,Vector2 point,float level=1f,float pitch=0f)
    {
        if (!clips.TryGetValue(id,out var clip)) return;
        if (id=="Ink") { if (age-lastInk<5) return; lastInk=age; }
        if (id=="Glass") { if (age-lastBlock<8) return; lastBlock=age; }
        if (id=="Pulse") { if (age-lastPop<5) return; lastPop=age; }
        if (id=="Surge") { if (age-lastSwirl<31) return; lastSwirl=age; }
        float pan=Math.Clamp((point.X-Main.LocalPlayer.Center.X)/840f,-.45f,.45f);
        Start(id,clip,level,pan,pitch,false);
    }

    private float Gain(float v,bool speaker)=>Math.Clamp(v*(speaker || talkTicks==0?1f:.55f)*
        (silent || manualMute ? 0 : Main.soundVolume),0,1);

    private void Start(string id,SoundEffect clip,float gain,float pan,float pitch,bool speech)
    {
        if (channels.Count>=MaxEffects)
        {
            int old=channels.FindIndex(c=>!c.Speech);
            if (old<0) return;
            Drop(old);
        }
        SoundEffectInstance sound=null;
        try
        {
            sound=clip.CreateInstance();
            sound.Volume=Gain(gain,speech);
            sound.Pan=pan;
            sound.Pitch=Math.Clamp(pitch,-1,1);
            sound.Play();
            channels.Add(new(sound,gain,speech,id));
            Starts++;
            Sample?.Invoke(id,gain,pan,pitch);
        }
        catch (Exception ex)
        {
            sound?.Dispose();
            if (++Failed<=3) ModContent.GetInstance<FocusProbe>().Logger.Warn($"Audio cue {id} failed ({ex.GetType().Name})");
        }
    }

    // One native loop per continuous source, with independent fade-outs.
    // There is no restart on a new camera packet, a hit or a dropped frame.
    private void Bed(Sustained loop,float amount,float pan,float pitch)
    {
        if (loop.Failed || (amount<=0 && loop.Source==null))return;
        if (!clips.TryGetValue(loop.Id,out var clip))return;
        try
        {
            bool begin=loop.Source==null;
            if(begin)
            {
                loop.Source=clip.CreateInstance();
                loop.Source.IsLooped=true;
                loop.Pan=pan;
            }
            loop.Pan=MathHelper.Lerp(loop.Pan,pan,.35f);
            loop.Level=amount>0?MathHelper.Lerp(loop.Level,amount,.155f):MathF.Max(0,loop.Level-.045f);
            if (loop.Level<=0)
            {
                loop.Clear();
                Sample?.Invoke(loop.Trace,0,0,0);
                return;
            }
            var x=loop.Source;
            x.Volume=Gain(loop.Level,false);
            x.Pan=loop.Pan;
            x.Pitch=pitch;
            if(begin){x.Play();Starts++;}
            Sample?.Invoke(loop.Trace,loop.Level,loop.Pan,pitch);
        }
        catch(Exception ex)
        {
            Failed++;
            loop.Failed=true;
            loop.Clear();
            ModContent.GetInstance<FocusProbe>().Logger.Warn($"Could not play loop {loop.Id} ({ex.GetType().Name})");
        }
    }

    internal void Sustain(float pressure,Vector2 position,float current)
    {
        float pan=Math.Clamp((position.X-Main.LocalPlayer.Center.X)/710f,-.53f,.53f);
        Bed(whirl,pressure,pan,0);
        Bed(charge,current,0,0);
    }

    internal void Step()
    {
        age++;
        manualMute=!Main.instance.IsActive || Main.gameMenu;
        for(int i=channels.Count-1;i>=0;i--)
        {
            var c=channels[i];
            if (c.Sound.State==SoundState.Stopped) Drop(i);
            else c.Sound.Volume=Gain(c.Gain,c.Speech);
        }
        if (talkTicks>0 && --talkTicks==0)
        {
            currentLine=null;
            string word=pending;
            pending=null;
            if (word!=null) PlayVoice(word);
        }
    }

    internal void Silence()
    {
        StopVoice();
        manualMute=true;
        for(int i=channels.Count-1;i>=0;i--) Drop(i);
        whirl.Clear();charge.Clear();
    }

    public void Dispose()
    {
        Silence();
        foreach(var c in local)c.Dispose();
        clips.Clear();
        local.Clear();
    }
}
