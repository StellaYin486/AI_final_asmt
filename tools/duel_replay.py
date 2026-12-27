"""Build the local lecture companion using the events from a verified one-take duel."""
import csv
import json
from pathlib import Path
from html import escape

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "work/ranges/v0.12.0/verified/5"
MOVIE = '宿傩决战·四连黑闪与四术式.mp4'


def prepare(base):
    cut = json.loads((base/"cut-list.json").read_text())
    runs = (base/"probe.log").read_text()
    lines = (base/"gesture.log").read_text().splitlines()
    rows = list(csv.reader((base/"combat.csv").read_text().splitlines()))
    assert cut["fps"] == 30 and len(cut["spans"]) == 1 and "PASS duel proof 5" in runs
    assert all(key in runs for key in ("stage=Victory peak=999999 hits=16 red=1 blue=6", "flashes=4 blocks=60", "hp=53170 hero=69","voices=4 fxErrors=0 shots=4"))
    start, stop, _ = cut["spans"][0]
    frames = [row for row in rows if row[0] == "video"]
    assert [int(row[1]) for row in frames] == list(range(start, stop, 2))
    assert len(frames) == cut["frames"] and (ROOT/"实机演示"/MOVIE).is_file()
    # Project each signal to the first recorded video frame that includes it.
    def frame(tick):
        return min(len(frames)-1, max(0, (int(tick)-start+1)//2))
    def event(name, n=0):
        return frame([row[1] for row in rows if row[0] == "audio" and row[2] == name][n])
    def pos(match):
        return next(i for i, v in enumerate(frames) if match(v))

    chapters = []
    def chapter(label, tint, title, subtitle, points):
        assert sorted(p[0] for p in points) == [p[0] for p in points]
        assert not chapters or points[0][0] > chapters[-1]["points"][-1][0]
        chapters.append(dict(label=label, tint=tint, title=title, subtitle=subtitle, points=points))

    chapter("登场","#ebbd7b","两面宿傩","暮色天台 · 标准局",[
        [0,"天台对峙","双方满血开局。宿傩有 72,000 点生命，五条悟不受咒力和技能冷却限制。","开局"],
        [event("Step"),"宿傩落地","角色向右跑近对手。近战前先拉近距离，普通斩击由无下限拦住。","移动"]])
    chapter("四连黑闪","#ff7789","四连黑闪","左键连段 · 逐次追击",[
        [pos(lambda v:v[7]=='Basic'),"两拳接侧踹","按住左键完成三段近战。第四段举起左掌，蓝球成形后松开左键。","近战"],
        [pos(lambda v:v[7]=='Window'),"蓝光出现","角色回正后重新按下左键。第一击的输入窗口约为 250 毫秒。","判定"],
        [event("Black",0),"第一击","命中后出现断开的红黑印记，下一次黑闪可以自动追上这个目标。","命中"],
        [event("Black",1),"第二击","短暂的虚影标记追击路径。第二次蓝光窗口约为 283 毫秒。","命中"],
        [event("Black",2),"第三击","追上被击退的敌人。第三次蓝光窗口约为 317 毫秒。","命中"],
        [pos(lambda v:v[7]=='Finale'),"空中终结","第四次窗口放宽到 350 毫秒。追至上方，特写后砸落，连击结束。","第四击"]])
    stats = [("red","赫","#ff7279","术式反转 · 赫","左手结印  /  鼠标瞄准",
              "左手手背朝左，小指靠近屏幕，食指竖起。锁定后红光卷向指尖。",
              "转腕，食指指向屏幕。红球沿鼠标指向射出，命中宿傩，造成 6,400 点直击伤害。"),
             ("blue","苍","#66cfff","术式顺转 · 苍","右手控球  /  左手移动",
              "右手握拳，掌边聚光。此时宿傩正在准备展开自己的领域。",
              "向镜头张掌成球。手腕倾斜控制横向速度，回正停住。本场苍对宿傩造成了六次伤害。"),
             ("void","无量空处","#99eef8","无量空处","右手侧掌  /  双指结印",
              "食指、中指交叉或并拢。锁定后保持 1.50 秒，特写期间依旧可以被特招打断。",
              "领域从脚下展开。宿傩停在世界斩预警中，玩家可以在冻结期间再次结印。"),
             ("purple","茈","#c299ff","虚式 · 茈","左手捏合  /  鼠标瞄准",
              "掌心向上，保持捏合。等待紫核悬停，右手鼠标准星对准宿傩身体中心。",
              "手掌方向不变，五指完全张开。满蓄球贯穿，中心命中享受高伤，擦边只结算外层伤害。")]
    for i,(skill,label,color,title,subtitle,lock_text,fire_text) in enumerate(stats,1):
        wire = [row.split()[2:] for row in lines if row.startswith(f"round={i} ")]
        assert [v[0] for v in wire]==(["READY","LOCK","CAST","END"] if i==2 else ["READY","LOCK","CAST"])
        assert all(ev[1]==skill for ev in wire[1:])
        ready=pos(lambda v:v[3]==str(i))
        locked=pos(lambda v:v[3]==str(i) and v[5]=='Charging' and v[6]==skill)
        cast=pos(lambda v:v[3]==str(i) and v[5] in ('Controlling','Idle') and v[6]==skill and int(v[1])>int(frames[locked][1]))
        points=[[ready,"按 G 开始识别","本轮只接收一次起手。按键本身不改变游戏速度和亮度。","G  /  READY"],
                [locked,"手势锁定",lock_text,"LOCK"],
                [cast,"术式释放",fire_text,"CAST"]]
        # Additional time marks are real game cues. Dialogue playback can be
        # queued, so LOCK uses the first Charging frame, not the voice start.
        if i==1:
            points += [[event("DrawSteel",0),"世界斩锁定","斜带已经固定，角色仍留在攻击范围。这次故意不躲，用来验证无下限的破绽。","预警"],
                       [event("Sever"),"无下限被突破","生命从 100 降到 69。若此时仍在结印，这次施法会取消。","受击"]]
        if i==2:
            points.insert(2,[event("Knell",1),"伏魔御厨子","宿傩结印，天台转为血月神殿。识别仍在进行，右手可以继续完成张掌动作。","领域"])
            points += [[event("DrawSteel",1),"灶 · 开","火矢落点固定，角色继续向右跑出圆圈。苍留在自己的世界坐标。","预警"],
                       [pos(lambda v:v[3]=='2' and v[6]=='blue' and v[5]=='Idle'),"离开爆点并收招","火矢在原锁定点爆炸，角色成功闪避。识别端收到收招动作并结束控球。","END"]]
        if i==4:
            points += [[event("Knell",2),"中心命中","画面记录 999,999 点中心伤害，宿傩的剩余 53,170 点生命归零。标准局没有转阶段锁血。","胜利"]]
        chapter(label,color,title,subtitle,points)
        # Milliseconds below are relative to the start of this recognition
        # request (in the source video), not measured transport latency.
        chapters[-1]["input"]=[int(wire[1][2]),int(wire[2][2]),int(wire[2][3])]
    return dict(chapters=chapters, frames=len(frames), fps=cut["fps"])


if __name__=="__main__":
    payload=json.dumps(prepare(BASE), ensure_ascii=False, separators=(',',':')).replace('</','<\\/')
    template=Path(__file__).with_name('duel_replay.template.html').read_text()
    page=template.replace('%%EVENTS%%',payload).replace('%%MOVIE%%',escape(MOVIE,quote=True))
    dest=ROOT/'实机演示/联动回放.html'
    dest.write_text(page)
    print(dest)
