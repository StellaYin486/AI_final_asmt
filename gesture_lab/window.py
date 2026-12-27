"""Guided collection. No camera access at import, launch, or resumption."""
import math
import time
import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk
import cv2

from .session import Session, HOME, diagnostics, observation
from .protocol import (BLUE_LABS, BLUE2_LAB, RED_LAB, RED_NO_CHARGE, RED3_LAB, RED4_LAB, RED2_NO_CHARGE, SIDE_LABS, RED_LABS, TURN, TURN_CUE, TURN_LABELS, THIRD, IDLE_ACTIONS, FORMAL, TRI, EXPLORATORY, FINGERS, HANDS, LABELS, LEVELS, PHASES, RED,
                       VOID_LABS, VOID2_LAB, VOID3_LAB, direction, duration, schedule)
from .features import measure

NAVY, CARD, INK, DIM = "#101921", "#192630", "#f4f6f4", "#aabeca"
MINT, AMBER = "#83e3bc", "#ffca83"
RIGHT_LABS = (*BLUE_LABS, *VOID_LABS)


def label(parent, text, size=14, color=INK, bold=False, **kwargs):
    style = ("PingFang SC", size, "bold" if bold else "normal")
    return tk.Label(parent, text=text, font=style, fg=color, bg=parent["bg"],
                    anchor="w", justify="left", **kwargs)


class Lab:
    def __init__(self, phase="pilot", home=HOME):
        self.phase, self.home = phase, home
        self.guided = phase in (*RIGHT_LABS, THIRD, *RED_LABS)
        self.calibrating_void = False
        self.root = tk.Tk()
        self.root.title("Focus Probe     /     单手动作实验室")
        self.root.configure(bg=NAVY)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        # Opening the built-in camera always requires the setup button.
        # A held space key must never approve a just-finished sample.
        keys = {"<space>": lambda: self.next() if self.state=="ready" else None,
                "<Return>": lambda: self.next() if self.state in ("review","done") else None,
                "<Escape>":self.close, "r":self.retry}
        for key, fn in keys.items():
            self.root.bind(key, lambda event, f=fn: (f(), "break")[1])
        self.camera = self.detector = self.session = None
        self.state = "setup"
        self.rows, self.menus = [], []
        self.w, self.h = 640, 360
        self.timer = None
        self.last_live = None
        self.cue = None
        self.resume = None
        self.tracker = None
        self._layout()
        self._latest()
        if phase==TURN:
            self.title.configure(text="实验二 · 茈的指尖释放")
            self.detail.configure(text="左手侧立，手掌基本固定。拇指同时接触食指和中指，无名指和小指伸直。")
            self.summary.configure(text=f"共 {len(schedule(phase,RED[0],0))} 次，每次采样 4 秒。\n保存关键点，不连接游戏。")
            self.prompt.configure(text="设置完成   /   镜头关闭")
            self.hint.configure(text="内置相机只在点击后开启。手腕与指尖完整入镜，右手尽量留在镜头外。")
        if phase==THIRD:
            self.title.configure(text="第三轮 · 茈的蓄力和释放")
            self.detail.configure(text="左手侧立，手掌基本固定。拇指同时接触食指和中指，无名指和小指伸直。")
            self.prompt.configure(text="设置完成   /   镜头关闭")
            self.hint.configure(text="蓝色显示识别状态。绿色提示决定动作时机，未锁定也按提示继续。")
            self.summary.configure(text=f"共 {len(schedule(phase,RED[0],0))} 次，每次 4 秒。可分段完成。\n只存关键点和检测记录。")
        if phase == RED_LAB:
            self.title.configure(text="赫 · 第一轮转腕验证")
            self.detail.configure(text="左手手背朝镜头，只竖食指，拇指压住其余三指。释放时食指伸直，转腕指向屏幕。")
            self.prompt.configure(text="设置完成   /   镜头关闭")
            self.hint.configure(text="手臂基本不动，转腕速度不限。蓝字显示识别状态，绿色提示决定动作时机。")
            self.summary.configure(text=f"共 {len(schedule(phase,RED[0],0))} 次，每次 4 秒。可分段完成。\n只存关键点和检测记录。")
        if phase in SIDE_LABS:
            self.title.configure(text=PHASES[phase])
            self.detail.configure(text="左手手背朝左，小指侧靠屏幕。只竖食指，拇指压住收拢的三指。转腕指向屏幕。")
            self.prompt.configure(text="准备就绪   /   镜头关闭")
            self.hint.configure(text="方向以你本人为准。镜像预览时仍用左手。尽量让手腕和指尖都留在取景框内。")
            self.summary.configure(text=f"共 {len(schedule(phase,RED[0],0))} 次，每次 4 秒。可分段完成。\n只存关键点和检测记录。")
        if phase == RED4_LAB:
            self.hint.configure(text="低位时让腕部贴近画面底边，四个指根和食指尖留在画面内。常规时手腕完整入镜。")
            self.summary.configure(text="共 8 次，每次 4 秒。\n跟随绿字，未锁定也照常做完。")
        if phase in BLUE_LABS:
            self.title.configure(text=PHASES[phase])
            self.detail.configure(text="右手拳心朝屏幕，只伸展手指张开。倾斜时掌心继续朝向屏幕，手腕尽量固定。")
            self.prompt.configure(text="准备就绪   /   镜头关闭")
            self.hint.configure(text="先分别校准右手张掌和握拳。左右以你本人为准。蓝字显示检测结果，绿字提示下一步。")
            self.summary.configure(text="右手校准 2 次，完整动作 6 次，\n对照 4 次。可分段完成。")
        if phase == VOID3_LAB:
            from .void3 import LOCK_S, VOICE_S
            from .void3_trial import TRIALS
            self.title.configure(text="无量空处 · 持续结印")
            self.detail.configure(text=f"右手掌心自然朝侧面。食指和中指并拢或交叉，其余手指收拢。稳定 {LOCK_S:g} 秒后锁定。")
            self.prompt.configure(text="准备就绪   /   镜头关闭")
            self.hint.configure(text=f"先校准右手。锁定后继续保持 {VOICE_S:g} 秒即可释放，张开五指可取消。绿字提示动作，蓝字显示进度。")
            self.summary.configure(text=f"共 {len(TRIALS)} 次，可分段完成。\n本轮模拟 {VOICE_S:g} 秒台词，不播放声音。")
        elif phase in VOID_LABS:
            from .void_trial import TRIALS, TRIALS2
            second = phase == VOID2_LAB
            total = len(TRIALS2 if second else TRIALS)
            self.title.configure(text="无量空处 · 右手侧掌" if second else "无量空处 · 右手结印")
            self.detail.configure(text="右手掌心自然朝侧面，食指和中指交叉，其余手指收拢。保持 0.3 秒，无需转掌。"
                                  if second else "右手食指和中指交叉，其余手指自然收拢。稳定保持 0.3 秒即可触发，无需松开。")
            self.prompt.configure(text="准备就绪   /   镜头关闭")
            self.hint.configure(text="先用右手张掌校准。左右以本人为准。绿字提示动作，蓝字显示识别结果。")
            self.summary.configure(text=f"共 {total} 次，可分段完成。\n仅保存关键点和检测记录。")
        if phase=="recheck":
            self.title.configure(text="复核 · 8 次")
            self.detail.configure(text="确认实际用手及捏合的两指。手腕完整入镜，另一只手留在画面外。")

    def _layout(self):
        pad = tk.Frame(self.root,bg=NAVY,padx=23,pady=18)
        pad.pack()
        top = tk.Frame(pad,bg=NAVY)
        top.pack(fill="x",pady=(0,12))
        label(top, "FOCUS    /    单手动作实验室",19,INK,True).pack(side="left")
        self.counter = label(top, PHASES[self.phase]+"    ·    相机关闭",14,MINT,True)
        self.counter.pack(side="right")
        body = tk.Frame(pad,bg=NAVY)
        body.pack(fill="x")
        left = tk.Frame(body,bg=CARD)
        left.pack(side="left",anchor="n")
        self.view = tk.Canvas(left, width=528, height=297, bg="#091015", highlightthickness=0)
        self.view.pack()
        self.layer = self.view.create_image(264,148,anchor="center")
        self.cover = self.view.create_text(264,147,text="相机未启动\n\n仅使用 Mac 内置镜头",fill=DIM,
                                           font=("PingFang SC",16), justify="center")
        self.track = tk.Canvas(left, width=528,height=4,bg="#324956",highlightthickness=0)
        self.track.pack()
        self.bar = self.track.create_rectangle(0,0,0,4,fill=MINT,outline="")
        self.prompt = label(left,"准备设置",19,MINT,True)
        self.prompt.pack(fill="x",padx=14,pady=(11,4))
        self.hint = label(left,"只在单次采样期间运行手部检测。",13,DIM,wraplength=496,height=2)
        self.hint.pack(fill="x",padx=14,pady=(0,11))
        side = tk.Frame(body,bg=CARD,padx=16,pady=12,width=298,height=399)
        side.pack(side="left",padx=(14,0),anchor="n")
        side.pack_propagate(False)
        self.title = label(side, "本轮设置",18,INK,True)
        self.title.pack(fill="x")
        self.detail = label(side, "先检查角度与光线，预览不计入样本。",13,DIM,wraplength=260,height=3)
        self.detail.pack(fill="x",pady=(2,7))
        self.signal = None
        if self.guided:
            self.hand = tk.StringVar(value=HANDS["Right" if self.phase in RIGHT_LABS else "Left"])
            self.finger = tk.StringVar(value=TRI if self.phase == THIRD else FINGERS["index"])
            self.red = tk.StringVar(value="本轮只测茈" if self.phase == THIRD else "食指")
            self.condition = self.menu(side,"采集条件",LEVELS,"desk")
            panel = tk.Frame(side,bg="#102030",padx=12,pady=10)
            panel.pack(fill="x",pady=(14,0))
            name = "无量空处" if self.phase in VOID_LABS else "苍" if self.phase in BLUE_LABS else "左手"
            label(panel,name+"    /    实时识别",12,DIM).pack(fill="x")
            self.signal = label(panel,"镜头关闭",23,"#8ccfff",True)
            self.signal.pack(fill="x",pady=(2,0))
        else:
            self.hand = self.menu(side,"结印手",HANDS,"Left")
            if self.phase==TURN or self.phase in FORMAL:
                self.finger = self.menu(side,"蓄力",{"triple":TRI},"triple")
            else:
                self.finger = self.menu(side,"弹指接触",FINGERS,"index")
            self.condition = self.menu(side,"采集条件",LEVELS,"desk")
            self.red = self.menu(side,"赫的映射",{"red_index":"食指","red_thumb":"拇指"},"red_index")
            if self.phase==TURN:
                self.red.set("本轮只测茈")
                for idx in (0,1,3):
                    self.menus[idx].configure(state="disabled")
            elif self.phase in FORMAL:
                self.menus[1].configure(state="disabled")
            elif self.phase in EXPLORATORY:
                self.menus[-1].configure(state="disabled")
                self.red.set("两种分开试采")
        total = len(schedule(self.phase,"red_index",0))
        self.summary = label(side, f"共 {total} 次独立动作，可以分段完成。\n仅保存关键点、时间和标签。",13,DIM,
                             wraplength=260)
        self.summary.pack(fill="x",pady=(12,0))
        buttons = tk.Frame(pad,bg=NAVY)
        buttons.pack(fill="x",pady=(16,0))
        self.main = tk.Button(buttons,text="打开内置相机",command=self.next,
                              width=18, font=("PingFang SC",15,"bold"),takefocus=False)
        self.main.pack(side="right")
        self.other = tk.Button(buttons,text="重做本次  R",command=self.retry,width=17,
                               state="disabled",takefocus=False)
        self.other.pack(side="right",padx=10)
        self.quit = tk.Button(buttons,text="退出  Esc",command=self.close,takefocus=False)
        self.quit.pack(side="left")
        label(buttons,"预览和采集均不保存影像",12,DIM).pack(side="left",padx=12)

    def menu(self, parent, caption, values, key):
        row = tk.Frame(parent,bg=CARD)
        row.pack(fill="x",pady=4)
        label(row,caption,14).pack(side="left")
        v = tk.StringVar(value=values[key])
        m = tk.OptionMenu(row,v,*values.values())
        m.configure(width=14,font=("PingFang SC",13),takefocus=False)
        m.pack(side="right")
        self.menus.append(m)
        return v

    def _latest(self):
        if not self.home.exists():
            return
        for path in sorted(self.home.glob("*_"+self.phase+"_*"),reverse=True):
            if not (path/"session.json").is_file():
                continue
            s = Session(path)
            if self.phase in FORMAL and s.meta["finger"] != "triple":
                continue  # never resume two-finger batches into the new protocol
            if not s.done and s.index:
                self.resume = s
                self.other.configure(state="normal",text=f"继续上次  {s.index}/{len(s.meta['labels'])}",
                                     command=self.restore)
                break

    def restore(self):
        if self.state!="setup" or self.resume is None:
            return
        self.session = self.resume
        m = self.session.meta
        self.hand.set(HANDS[m["hand"]])
        self.finger.set(TRI if m["finger"]=="triple" else FINGERS[m["finger"]])
        self.condition.set(LEVELS[m["condition"]])
        if self.phase not in EXPLORATORY:
            self.red.set("食指" if m["red"]=="red_index" else "拇指")
        self.other.configure(state="disabled")
        for menu in self.menus:
            menu.configure(state="disabled")
        self.title.configure(text="已恢复上次设置")
        self.detail.configure(text="从上次保存的位置继续。相机仍处于关闭状态。")
        self.counter.configure(text=f"{PHASES[self.phase]}    ·    已完成 {self.session.index} 次")

    def _open_camera(self):
        from ai_backend.camera import MacCamera
        from ai_backend.vision import Detector
        self.detector = Detector()
        self.camera = MacCamera().start()

    def begin(self):
        self.state="opening"
        self.main.configure(state="disabled")
        self.prompt.configure(text="正在准备本机预览…")
        self.root.update_idletasks()
        try:
            self._open_camera()
            def key(options, var):
                return next(k for k,v in options.items() if var.get()==v)
            if self.session is None:
                finger = "triple" if self.finger.get()==TRI else key(FINGERS,self.finger)
                self.session = Session.create(key(HANDS,self.hand),finger,
                    RED[1] if self.red.get()=="拇指" else RED[0],
                    key(LEVELS,self.condition),self.phase,self.home)
            for menu in self.menus:
                menu.configure(state="disabled")
            self.other.configure(command=self.retry, state="disabled",text="重做本次  R")
            self.view.itemconfigure(self.cover,state="hidden")
            self.ready()
            self.tick()
        except Exception as e:
            self.failed(e)

    def ready(self):
        s = self.session
        self.rows = []
        self.cue = None
        self._void_cancel_prompt = False
        self.tracker = None
        self.hint.configure(fg=DIM)
        if self.signal is not None:
            self.signal.configure(text="镜头关闭" if s.done else "仅预览")
        if s.done:
            self.state="done"
            self.release()
            self.view.itemconfigure(self.layer,image="")
            self.photo = None
            self.view.itemconfigure(self.cover,state="normal",text="本批次已完成\n\n相机已关闭")
            self.prompt.configure(text="已保存本批次关键点与质量报告")
            self.hint.configure(text=f"项目内 work/gesture_lab/{s.path.name}")
            self.title.configure(text="采样完成")
            self.detail.configure(text="没有训练或替换模型，游戏行为未改变。")
            self.summary.configure(text="已自动退出相机预览。")
            self.main.configure(text="完成并退出",state="normal")
            self.counter.configure(text=f"{PHASES[self.phase]}    ·    完成 {s.index} 次")
            self.other.configure(state="disabled")
            return
        if self.phase in BLUE_LABS:
            from .blue_trial import TITLES, preview
            n,txt = TITLES[s.label],preview(s.label)
        elif self.phase == VOID3_LAB:
            from .void3_trial import CAL, TITLES, preview
            self.calibrating_void = s.label == CAL
            n,txt = TITLES[s.label],preview(s.label)
        elif self.phase in VOID_LABS:
            from .void_trial import CAL, TITLES, preview
            self.calibrating_void = s.label == CAL
            n,txt = TITLES[s.label],preview(s.label, second=self.phase == VOID2_LAB)
        else:
            n, txt = LABELS[s.label]
        self.counter.configure(text=f"{PHASES[self.phase]}    ·    {s.index+1:02d} / {len(s.meta['labels']):02d}")
        self.state="ready"
        self.title.configure(text=n)
        self.detail.configure(text=txt)
        self.summary.configure(text="按下后倒计时 2 秒。\n每次之间放下手，再重新起手。" if not s.heldout else
                               "每次 4 秒，保留失败和漏检。\n正式评估不重复挑选好样本。")
        self.prompt.configure(text="仅预览   /   按空格准备",fg=MINT)
        hint = ("从键鼠位置起手，看到开始提示后完成动作。" if s.heldout else
                "在倒计时内摆好准备姿势，按屏幕提示完成动作。")
        if s.label in ("pinch_only","slow_open","purple"):
            hint += "  本轮用"+self.finger.get()+"。"
        if s.label in TURN_LABELS:
            if s.heldout:
                self.detail.configure(text=txt.replace("提示后", "随后"))
                hint = "从键鼠位置起手。手掌侧立，位置基本固定。"
            else:
                hint = ("倒计时内五指全开，指尖朝屏幕，保持到结束。" if s.label=="turn_direct"
                        else "拇指同时接触食指和中指，无名指和小指伸直。等绿色提示。")
                self.summary.configure(text="手掌侧立，位置基本固定。\n每次之间放下手，再重新起手。")
        if self.phase == THIRD:
            if s.label in IDLE_ACTIONS:
                hint = "倒计时期间左手留在键盘上。看到绿色文字才开始动作。"
            elif s.label == "turn_direct":
                hint = "从倒计时开始五指全开，指尖朝屏幕，保持到结束。"
            else:
                hint = "倒计时内三指捏合，另两指伸直。手腕留在框内。"
            self.summary.configure(text="蓝字显示识别状态。\n按绿色提示继续，不必等锁定。")
        if self.phase == RED_LAB:
            if s.label in RED_NO_CHARGE:
                hint = "倒计时内准备好。" + direction(self.phase, s.label, 0) + "。"
            else:
                hint = "左手手背朝镜头，只竖食指。中指、无名指和小指收好，拇指压在上面。"
            self.summary.configure(text="蓝字显示识别状态。\n照绿色提示做，不必等锁定。")
        if self.phase in SIDE_LABS:
            hint = "左手手背朝左，小指侧靠屏幕。食指向上，拇指压住收拢的三指。"
            if s.label in RED2_NO_CHARGE:
                hint = "本次做对照。" + direction(self.phase, s.label, 0) + "。"
            if s.label == "side_purple":
                hint = "本次做茈。拇指同时接触食指和中指，无名指和小指伸直。"
            self.summary.configure(text="看绿色提示做动作，不必等锁定。\n蓝字只显示赫的识别结果。")
        if self.phase == RED3_LAB and s.label not in RED2_NO_CHARGE:
            self.summary.configure(text="绿字决定动作时机，照提示继续。\n蓝字显示蓄力和释放状态。")
            if s.index + 1 in s.meta["slight_angle_trials"]:
                hint = "小指侧仍靠屏幕。手背比平常稍微朝镜头偏一点，只竖食指。"
        if self.phase == RED4_LAB:
            low = s.index + 1 in s.meta["low_trials"]
            height = "低位" if low else "常规"
            self.title.configure(text=height + " · " + n.split(" · ")[-1])
            if low:
                hint = "低位起手，腕部贴近画面底边或略低。四个指根和食指尖留在画面内，小指侧靠屏幕。"
            elif s.label != "side_direct":
                hint = "常规起手，手腕完整入镜。左手手背朝左，小指侧靠屏幕，只竖食指。"
            self.summary.configure(text="绿字出现再按要求做动作。\n蓝字只显示识别状态，不必等锁定。")
        if self.phase in BLUE_LABS:
            from .blue_trial import CAL, calibration, records
            hint = direction(self.phase,s.label,0)+"。左右以本人为准，跟随文字操作。"
            self.summary.configure(text=f"本次 {duration(self.phase,s.label):g} 秒。绿字变化再做下一步。\n蓝字显示当前识别结果。")
            if s.label in CAL:
                self.summary.configure(text="仅校准右手。\n倒计时内摆好，保持至结束。")
            elif self.phase==BLUE2_LAB and s.label.endswith(("_soft","_hard")):
                hint += " 轻倾和多倾用自己舒服的两档，保持到回正提示，不需要转到极限。"
            elif s.index==2:
                config=calibration(records(s,2))
                hint += " " + ("校准完成。" if config["ready"] else "校准未通过，以下仅供诊断。")
        if self.phase in VOID_LABS:
            hint = direction(self.phase,s.label,0)+"。手腕和指尖尽量留在框内。"
            if self.phase == VOID2_LAB:
                if s.label == "seal_natural":
                    hint = "右手留在鼠标位置，等绿字出现后再抬手结印。掌心自然朝侧面，无需转掌。"
                elif s.label in ("seal_parallel", "seal_parallel_tilt"):
                    hint = direction(self.phase,s.label,0)+"。并指时请让手腕和指尖完整入镜。"
            if self.calibrating_void:
                self.summary.configure(text="倒计时内摆好右手。\n保持 2 秒，直到校准结束。")
            elif self.phase == VOID3_LAB:
                from .void3 import LOCK_S, VOICE_S
                from .void3_trial import CASTS, CANCELS
                hint = direction(self.phase,s.label,0)+"。等绿字出现后再做动作，手腕和指尖留在框内。"
                if s.label in CANCELS:
                    self.summary.configure(text="本次练习取消。\n绿字提示解除时立即张开五指。")
                elif s.label in CASTS:
                    self.summary.configure(text=f"稳定 {LOCK_S:g} 秒后锁定。\n继续保持 {VOICE_S:g} 秒，模拟台词后释放。")
                else:
                    self.summary.configure(text="本次做对照，按绿字完成动作。\n蓝字只显示识别结果。")
            else:
                self.summary.configure(text="绿字出现后再做动作。\n蓝字只显示无量空处的识别结果。")
        self.hint.configure(text=hint)
        self.main.configure(text="准备采样  空格",state="normal")
        self.other.configure(state="disabled")
        self.track.coords(self.bar,0,0,0,4)

    def next(self):
        if self.state=="setup":
            self.begin()
        elif self.state=="ready" and self.last_live is not None:
            self.state="countdown"
            if self.signal is not None:
                self.signal.configure(text="准备中")
            self.start=time.monotonic()+2
            self.main.configure(text="采样中",state="disabled")
        elif self.state=="review":
            try:
                self.commit()
            except (ValueError, OSError) as error:
                self.failed(error)
        elif self.state=="done":
            self.close()

    def retry(self):
        if self.state in ("review","recalibrate") and not self.session.heldout:
            self.ready()

    def commit(self, interrupted=False):
        result = self.tracker.result() if self.tracker is not None else None
        self.session.commit(self.rows,self.w,self.h,self.cue,interrupted,live_result=result)
        self.state = "saved"
        self.session.report()
        if not interrupted:
            self.ready()

    def review(self):
        s = self.session
        if s.heldout:
            self.commit()
            return
        if self.guided:
            event = self.tracker.result() if self.rows else None
            # A failed right-hand calibration cannot identify the following
            # attempts. Block both Return and the save button until a retry.
            if self.calibrating_void and (not event or not event["check"]["ready"]):
                self.state = "recalibrate"
                self.signal.configure(text="校准未通过")
                self.prompt.configure(text="请按 R 重新校准右手",fg=AMBER)
                self.hint.configure(text=event["check"]["note"] if event else "没有取得可用帧。",fg=AMBER)
                self.summary.configure(text="本次未保存。\n只让右手入镜，掌心朝向屏幕。")
                self.main.configure(state="disabled",text="等待重新校准")
                self.other.configure(state="normal")
                return
            if not self.rows:
                self.commit(interrupted=True)
                self.ready()
                self.hint.configure(text="采样中无可用帧，已按中断记录。")
                return
            self.state = "review"
            if self.phase in BLUE_LABS:
                from .blue_trial import CAL, calibration, records
                if s.label in CAL:
                    previous=records(s,2)
                    data=previous+[dict(label=s.label,rows=self.rows,width=self.w,height=self.h,interrupted=False)]
                    note=calibration(data)
                    detail="校准已记录" if (note["ready"] or (not previous and "标签 " in note["note"])) else "校准不稳，可按 R 重试"
                else:
                    outcomes = [r["event"] for r in self.rows]
                    detail="已释放" if "cast" in outcomes else "已握拳，未释放" if "arm" in outcomes else "未识别释放"
            elif self.phase == VOID3_LAB and not self.calibrating_void:
                if event["fired"]:
                    detail = "已释放"
                elif event["cancel"] is not None:
                    detail = {"released": "已取消 · 松手", "lost": "已取消 · 跟踪中断",
                              "switched": "已取消 · 换手", "timeout": "已取消 · 超时"}.get(event["reason"], "已取消")
                elif event["lock"] is not None:
                    detail = "已锁定，未释放"
                else:
                    detail = "未锁定"
            elif self.phase in VOID_LABS:
                detail = "右手校准通过" if self.calibrating_void else "已触发" if event["fired"] else "未触发"
            elif event["fired"]:
                detail = "已确认释放"
            elif event["locked"]:
                detail = "蓄力完成，未释放"
            elif event["armed"]:
                detail = "已解除蓄力，未释放" if self.phase == RED4_LAB else "曾经蓄力，跟踪中断"
            else:
                detail = "未锁定蓄力"
            self.signal.configure(text="采样结束")
            self.prompt.configure(text="待确认   /   "+detail,fg=INK)
            self.hint.configure(text="以实际做出的动作为准。识别有误也请保留。",fg=DIM)
            if self.phase in BLUE_LABS and s.label in CAL:
                self.hint.configure(text=note["note"])
            self.summary.configure(text="回车保存并继续。\n仅在动作做错或被打断时重做。")
            self.main.configure(state="normal",text="保存并继续  ↵")
            self.other.configure(state="normal")
            return
        if not self.rows:
            self.ready()
            self.hint.configure(text="没有取得可用帧，本次未保存。")
            return
        self.state="review"
        q = diagnostics(s.label,self.rows,self.w,self.h,s.meta["finger"])
        self.prompt.configure(text=f"待确认   /   单手 {q['single_fraction']:.0%}    ·    {q['fps']:.1f} 帧/秒",
                              fg=AMBER if q["warnings"] else MINT)
        notes = list(q["warnings"])
        if s.label in TURN_LABELS:
            event=q["turn"]
            detail=("已见释放动作" if event["fired"] else "已见蓄力，未确认释放" if event["armed"]
                    else "未确认三指蓄力")
            self.prompt.configure(text="待确认   /   "+detail)
            notes.append("只检查动作是否按要求完成，未识别也请保存。")
        if s.label in ("purple","pinch_only","slow_open"):
            fired = q["flick"][q["selected_gap"]]["fired"]
            notes.append("初版规则检测到弹出" if fired else "初版规则未检测到弹出")
            if self.phase=="recheck":
                from .replay import candidate
                result=candidate(self.rows, self.w, self.h, q["selected_gap"])
                notes.append("候选规则检测到弹出" if result["fired"] else "候选规则未检测到弹出")
        if s.label in ("parallel","v","void") and q["crossed_fraction"] is not None:
            notes.append(f"投影相交帧占比 {q['crossed_fraction']:.0%}")
        self.hint.configure(text="  ·  ".join(notes) or "该次数据暂存内存，请确认是否按提示完成。")
        self.summary.configure(text="动作做对但算法没检测到也请保留。\n仅在动作做错或被打断时重做。")
        self.main.configure(state="normal",text="保存并继续  ↵")
        self.other.configure(state="normal")

    def tick(self):
        self.timer=None
        if self.state in ("done","closed"):
            return
        try:
            item = self.camera.read()
            if item is None:
                self.close()
                return
            bgr, captured = item
            self.last_live = captured
            self.h,self.w = bgr.shape[:2]
            frame = cv2.flip(bgr,1)
            if self.state=="countdown":
                wait = self.start - time.monotonic()
                if wait > 0:
                    resting = self.session.heldout or self.session.label in IDLE_ACTIONS
                    prep = "手放在键鼠上" if resting else "摆好起手姿势"
                    if self.phase in (*SIDE_LABS, *RIGHT_LABS):
                        prep = direction(self.phase, self.session.label, 0)
                    self.prompt.configure(text=f"准备    {math.ceil(wait)}    /    "+prep,fg=AMBER)
                else:
                    self.start = time.monotonic()
                    self.state="sampling"
                    if self.phase in BLUE_LABS:
                        from .blue_trial import Live, calibration, records
                        self.tracker=Live(self.w,self.h,self.session.label,calibration(records(self.session,2)),
                                          second=self.phase==BLUE2_LAB)
                    elif self.phase == VOID3_LAB:
                        from .void_trial import calibration, records
                        from .void3_trial import Live
                        self.tracker = Live(self.w,self.h,self.session.label,calibration(records(self.session,1)))
                    elif self.phase in VOID_LABS:
                        from .void_trial import Live, calibration, records
                        self.tracker=Live(self.w,self.h,self.session.label,calibration(records(self.session,1)),
                                          second=self.phase == VOID2_LAB)
                    elif self.guided:
                        if self.phase in RED_LABS:
                            from .trial_red import RULES
                            Tracker = RULES[self.phase].Tracker
                        else:
                            from .fingers3 import Tracker
                        self.tracker = Tracker(self.w, self.h)
                    self.hint.configure(text=self.detail["text"])
            if self.state=="sampling":
                import ai_backend.vision as vision
                key = self.session.label
                total = duration(self.phase,key)
                t = captured - self.start
                elapsed = time.monotonic() - self.start
                self.track.coords(self.bar,0,0,528*min(1,elapsed/total),4)
                if round(t,6) >= total:
                    self.review()
                else:
                    # Cue is fixed by the clock. Waiting for a successful lock
                    # would hide missed charges and shift the release window.
                    guided = key in TURN_LABELS or self.guided
                    if self.phase in BLUE_LABS:
                        previous=len(self.tracker.cues)
                        message=self.tracker.prompt(elapsed)
                        if self.tracker.cues:
                            self.cue=self.tracker.cues[0]
                        if self.phase==BLUE2_LAB:
                            from .blue_trial import stages
                            next_at=next((c for c in stages(key,second=True) if c>elapsed),total)
                            remaining=next_at-elapsed
                            if previous!=len(self.tracker.cues):
                                self.hint.configure(text=f"第 {self.tracker.next_stage} 步    /    "+self.detail["text"])
                        else:
                            remaining=total-elapsed
                        self.prompt.configure(text=message+f"    {max(0,remaining):.1f} s",
                                              fg=MINT if self.cue else AMBER)
                        if previous!=len(self.tracker.cues):
                            self.root.update_idletasks()
                    show_cue = (guided and self.phase not in BLUE_LABS and not self.calibrating_void
                                and not self.session.heldout and elapsed >= TURN_CUE)
                    if show_cue and self.cue is None and elapsed < total:
                        self.cue = min(total-.000001, round(elapsed,6))
                        if self.guided:
                            self.prompt.configure(text=direction(self.phase,key,elapsed),fg=MINT)
                            self.root.update_idletasks()
                    if self.phase not in BLUE_LABS and key in ("purple","slow_open") and not self.session.heldout and elapsed>=.95 and self.cue is None:
                        self.cue=round(elapsed,6)
                    color=MINT if guided and self.cue is not None else AMBER
                    if self.phase not in BLUE_LABS and not self._void_cancel_prompt:
                        self.prompt.configure(text=direction(self.phase,key,elapsed)+f"    {max(0,total-elapsed):.1f} s",fg=color)
                    if self.tracker is not None:
                        if (self.w,self.h) != (self.tracker.width,self.tracker.height):
                            self.w,self.h = self.tracker.width,self.tracker.height
                            raise ValueError("采样时画面尺寸变化，本次已中断。")
                    if t>=0 and (not self.rows or t>self.rows[-1]['t']+.00001):
                        frame, hands, _ = self.detector.detect(bgr)
                        if self.phase == VOID3_LAB:
                            self.tracker.cue = self.cue
                        self.rows.append(self.tracker.frame(t,hands) if self.phase in RIGHT_LABS else observation(t,hands))
                        if not self.session.heldout:
                            # Keep the raw estimated handedness in observations, but
                            # omit the ambiguous mirrored label in the display.
                            overlay = [(p,"") for p,_ in hands] if self.phase in (*SIDE_LABS,*RIGHT_LABS) else hands
                            vision.draw_hands(frame,overlay,0)
                            if self.guided:
                                self._live_feedback(self.rows[-1])
                            else:
                                self.metrics(hands,frame)
            if self.guided and self.state in ("ready","countdown","sampling"):
                self._draw_guide(frame)
            if self.state in ("closed","done"):
                return
            image = Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
            image.thumbnail((528,297))
            self.photo=ImageTk.PhotoImage(image)
            self.view.itemconfigure(self.layer,image=self.photo)
            self.timer=self.root.after(4,self.tick)
        except Exception as e:
            self.failed(e)

    def _live_feedback(self,row):
        if self.phase in VOID_LABS:
            if self.phase == VOID3_LAB:
                from .void3_trial import status, CANCELS
                if row["event"] == "lock" and self.session.label in CANCELS:
                    # Keep the second instruction visible even if tracking is lost.
                    self._void_cancel_prompt = True
                    self.prompt.configure(text="现在张开五指，解除结印",fg=MINT)
                    self.root.update_idletasks()
            else:
                from .void_trial import status
            self.signal.configure(text=status(row))
            if self.phase in (VOID2_LAB, VOID3_LAB):
                if row["signal"] == "invalid" and row["points"] is not None and row["points"][0][1] >= .95:
                    self.hint.configure(text="手腕偏低，可稍抬高右手，让手腕和指尖都留在画面里。", fg=AMBER)
                else:
                    self.hint.configure(text=self.detail["text"], fg=DIM)
            return
        if self.phase in BLUE_LABS:
            from .blue_trial import status
            self.signal.configure(text=status(row))
            return
        from .trial3 import live_status, near_edge
        self.tracker.push(row)
        status = live_status(self.tracker,row)
        if self.phase in (RED3_LAB, RED4_LAB) and self.tracker.charging:
            status = "正在蓄力"
        self.signal.configure(text=status)
        if self.phase == RED4_LAB:
            # Do not prompt corrections on the very edge being tested.
            self.hint.configure(text="按绿色提示完成动作。腕点靠近底边也照常继续。", fg=DIM)
        elif self.phase in SIDE_LABS and row["points"] is not None and row["points"][0][1] > 1.03:
            self.hint.configure(text="腕点超出下沿，本次照常完成。下次起手时把左手稍抬高。", fg=AMBER)
        elif near_edge(row):
            self.hint.configure(text="手腕靠近边缘，本次继续。下次起手可向框内移一点。", fg=AMBER)
        else:
            self.hint.configure(text="按绿色提示完成动作。蓝字只显示识别状态。",fg=DIM)

    def _draw_guide(self,frame):
        # Draw on the mirror used for display, never on inference input.
        from .trial3 import MARGINS, near_edge
        left,top,right,bottom = MARGINS
        h,w = frame.shape[:2]
        if self.phase == RED4_LAB and self.session.index+1 in self.session.meta["low_trials"]:
            # Use the actual lower edge instead of the usual 10% inset.
            v = h-3
            cv2.line(frame, (int(.06*w), v), (int(.94*w), v), (90,176,249), 3, cv2.LINE_AA)
            return
        caution = self.state=="sampling" and self.rows and near_edge(self.rows[-1])
        colour = (90,176,249) if caution else (238,205,137)
        p, q = int(left*w), int(right*w)
        u, v = int(top*h), int(bottom*h)
        for x,dx in ((p,1),(q,-1)):
            for y,dy in ((u,1),(v,-1)):
                cv2.line(frame,(x,y),(x+dx*22,y),colour,2,cv2.LINE_AA)
                cv2.line(frame,(x,y),(x,y+dy*22),colour,2,cv2.LINE_AA)

    def metrics(self,hands,frame):
        if len(hands)!=1:
            self.hint.configure(text="本帧未检出手" if not hands else "画面内有多只手，本帧不选手")
            return
        p, _ = hands[0]
        try:
            m=measure(p,self.w,self.h)
        except ValueError:
            self.hint.configure(text="本帧关键点异常")
            return
        for i in (4,8,12):
            x,y=map(int,p[i,:2]*(self.w,self.h))
            cv2.putText(frame,str(i),(x+6,y-5),cv2.FONT_HERSHEY_SIMPLEX,.55,(100,244,220),2,cv2.LINE_AA)
        if self.session.label in TURN_LABELS:
            # Feedback is descriptive only. Score the complete sequence at the end.
            from .turn import shape
            g=shape(p,self.w,self.h)
            if not g:
                self.hint.configure(text="本帧掌部位置不完整，保持手腕入镜。")
            else:
                self.hint.configure(text=f"食指与中指伸直度 {g['inner']:.0%}    无名指与小指伸直度 {g['outer']:.0%}")
            return
        self.hint.configure(text=f"拇食距 {m['pinch8']:.2f}    拇中距 {m['pinch12']:.2f}    食指 {m['index_angle']:.0f}°    中指 {m['middle_angle']:.0f}°"
                            + ("    投影交叉" if m['crossed'] else ""))

    def release(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer=None
        if self.camera is not None:
            self.camera.release()
            self.camera=None
        if self.detector is not None:
            self.detector.close()
            self.detector=None

    def failed(self,exc):
        self.release()
        messagebox.showerror("采集已停止",str(exc),parent=self.root)
        self.close()

    def close(self):
        self.release()
        try:
            if (self.state=="sampling" and not self.session.done and not self.calibrating_void and
                    (self.session.heldout or self.guided)):
                self.commit(interrupted=True)
        finally:
            self.state="closed"
            self.root.destroy()
