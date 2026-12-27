"""Local, guided collection for the shared four-gesture recognizer.

The prompt schedule is owned by the UI. Only fresh observations enter the
tracker. Formal tasks use clock-driven cues even when the tracker disagrees.
"""
import argparse
import math
import time
import tkinter as tk
from tkinter import messagebox

import cv2
from PIL import Image, ImageTk

from . import joint
from .mixed_data import (CAL, FORMAL_SCHEDULE, PHASES, PILOT_PHASES, ROOT,
                         Session, default_schedule, plan)

BASE, PANEL, IMAGE = "#101a23", "#192933", "#081017"
WHITE, SECONDARY, MINT, CYAN = "#f0f6f9", "#b1c4cf", "#85e4c3", "#8bd1ff"
AMBER, ALERT = "#ffd18b", "#ffb085"
SKILLS = {"purple": "茈", "red": "赫", "blue": "苍", "void": "无量空处"}
ENVIRONMENT = {
    "pilot": "先练习四种起手、释放和取消。可查看实时结果，本批不用于正式训练。",
    "train_desk": "保持平常的坐姿和光照。手腕、指尖都要入镜。",
    "train_angle": "稍微改变手和相机的距离、角度。不要刻意扭转手腕。",
    "train_light": "电脑保持原位，手回到第一批的距离。微调台灯亮度或朝向，不方便时换个时段。",
    "val": "在与训练不同的时段采集。自动保存所有动作，含漏检和中断。",
    "test": "独立测试。使用新时段，不展示预测，所有动作均自动保存。",
    "recheck": "复核苍的回正、收招和无量空处的主动取消。本批只供开发检查。",
}


def label(parent, text="", size=14, color=WHITE, bold=False, **kwargs):
    font = ("PingFang SC", size, "bold" if bold else "normal")
    return tk.Label(parent, text=text, fg=color, bg=parent["bg"], font=font,
                    anchor="w", justify="left", **kwargs)


class MixedLab:
    def __init__(self, phase="pilot", home=ROOT):
        self.home = home
        self.state = "setup"
        self.camera = self.detector = self.timer = self.session = None
        self.tracker = self.photo = None
        self.root = tk.Tk()
        self.root.title("Focus Probe  ·  四术式联合实验")
        self.root.configure(bg=BASE)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._layout()
        self.root.bind("<Escape>", lambda e: self.close())
        self.root.bind("<space>", lambda e: self.next() if self.state == "ready" else None)
        self.root.bind("<Return>", lambda e: self.next() if self.state in ("review", "done") else None)
        self.root.bind("r", lambda e: self.retry())
        self.select(phase)

    def _layout(self):
        outer = tk.Frame(self.root, bg=BASE, padx=22, pady=17)
        outer.pack()
        header = tk.Frame(outer, bg=BASE)
        header.pack(fill="x", pady=(0, 12))
        label(header, "FOCUS    /    四术式联合实验", 18, WHITE, True).pack(side="left")
        self.counter = label(header, size=14, color=MINT, bold=True)
        self.counter.pack(side="right")
        body = tk.Frame(outer, bg=BASE)
        body.pack()
        left = tk.Frame(body, bg=PANEL, width=544, height=426)
        left.pack_propagate(False)
        left.pack(side="left", anchor="n")
        self.view = tk.Canvas(left, width=544, height=306, bg=IMAGE, highlightthickness=0)
        self.view.pack()
        self.layer = self.view.create_image(272, 153)
        self.cover = self.view.create_text(272, 153, text="相机关闭\n\n只使用 Mac 内置镜头",
                                           fill=SECONDARY, font=("PingFang SC", 16), justify="center")
        self.track = tk.Canvas(left, width=544, height=4, bg="#30434e", highlightthickness=0)
        self.track.pack()
        self.bar = self.track.create_rectangle(0, 0, 0, 4, fill=MINT, outline="")
        self.prompt = label(left, size=19, color=MINT, bold=True, wraplength=508, height=2, padx=14)
        self.prompt.pack(fill="x", pady=(5, 0))
        self.hint = label(left, size=13, color=SECONDARY, wraplength=512, height=2)
        self.hint.pack(fill="x", padx=14, pady=(0, 6))

        side = tk.Frame(body, bg=PANEL, width=314, height=426, padx=15, pady=12)
        side.pack_propagate(False)
        side.pack(side="right", padx=(14, 0))
        label(side, "采集阶段", 13, SECONDARY).pack(fill="x")
        self.phase_name = tk.StringVar(self.root)
        self.menu = tk.OptionMenu(side, self.phase_name, *PHASES.values(),
                                  command=lambda name: self.select(next(p for p in PHASES if PHASES[p] == name)))
        self.menu.configure(font=("PingFang SC", 14), takefocus=False)
        self.menu.pack(fill="x", pady=(4, 10))
        self.title = label(side, size=17, bold=True, wraplength=278)
        self.title.pack(fill="x")
        self.detail = label(side, size=14, color=SECONDARY, wraplength=278, height=4)
        self.detail.pack(fill="x", pady=(0, 7))
        panel = tk.Frame(side, bg=BASE, padx=12, pady=9)
        panel.pack(fill="x")
        self.panel_title = label(panel, size=12, color=SECONDARY)
        self.panel_title.pack(fill="x")
        self.signal = label(panel, size=17, color=CYAN, bold=True, wraplength=252)
        self.signal.pack(fill="x", pady=(2, 0))
        self.summary = label(side, size=13, color=SECONDARY, wraplength=278)
        self.summary.pack(fill="x", pady=(14, 0))

        buttons = tk.Frame(outer, bg=BASE)
        buttons.pack(fill="x", pady=(13, 0))
        tk.Button(buttons, text="退出  Esc", takefocus=False, command=self.close).pack(side="left")
        label(buttons, "仅保存关键点和实验记录，不保存影像", 12, SECONDARY).pack(side="left", padx=12)
        self.main = tk.Button(buttons, width=18, command=self.next, takefocus=False,
                              font=("PingFang SC", 14, "bold"))
        self.main.pack(side="right")
        self.other = tk.Button(buttons, width=12, text="重做  R", command=self.retry,
                               takefocus=False, state="disabled")
        self.other.pack(side="right", padx=10)

    def select(self, phase):
        if self.state != "setup":
            return
        self.phase = phase
        self.phase_name.set(PHASES[phase])
        self.panel_title.configure(text="识别反馈" if phase in PILOT_PHASES else "采集状态")
        self.signal.configure(text="相机关闭")
        self.prompt.configure(text="选择阶段，打开内置相机")
        self.hint.configure(text="打开后先看镜像预览，按空格开始倒计时。")
        self.detail.configure(text=ENVIRONMENT[phase])
        try:
            self.session = Session.latest(phase, root=self.home)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.main.configure(text="进度读取失败", state="disabled")
            self.title.configure(text="请检查本地记录")
            self.summary.configure(text=str(exc))
            self.counter.configure(text="记录未改动")
            return
        n = len(plan(phase))
        schedule = self.session.schedule_id if self.session else default_schedule(phase)
        if schedule == FORMAL_SCHEDULE:
            self.hint.configure(text="倒计时内摆好起手姿势，绿字出现后保持，按提示变换动作。")
        done = self.session.index if self.session else 0
        self.title.configure(text="续接未完成的批次" if done else "准备采集")
        self.summary.configure(text=f"校准 {len(CAL)} 次，动作 {n-len(CAL)} 次。\n"
                                    "右手张掌、右手握拳、左手张掌。\n镜头只在点击按钮后开启。")
        self.counter.configure(text=f"已保存  {done} / {n}")
        self.main.configure(text="打开内置相机并继续" if done else "打开内置相机", state="normal")

    def _open_camera(self):
        from ai_backend.camera import MacCamera
        from ai_backend.vision import Detector
        self.detector = Detector()
        self.camera = MacCamera().start()

    def next(self):
        try:
            if self.state == "setup":
                self.state = "opening"
                self.menu.configure(state="disabled")
                self.main.configure(state="disabled")
                self.prompt.configure(text="正在准备镜像预览…")
                self.root.update_idletasks()
                self._open_camera()
                if self.session is None:
                    self.session = Session.create(self.phase, root=self.home)
                self.view.itemconfigure(self.cover, state="hidden")
                self.ready()
                self.tick()
            elif self.state == "ready":
                self.state = "countdown"
                self.countdown_end = time.monotonic() + 2
                self.main.configure(text="准备中", state="disabled")
            elif self.state == "review":
                self._save()
                self.ready()
            elif self.state == "done":
                self.close()
        except Exception as exc:
            self.close(exc)

    def ready(self):
        s = self.session
        self.rows, self.cues, self.events = [], [], []
        self.tracker = None
        self.other.configure(state="disabled")
        self.prompt.configure(fg=MINT, bg=PANEL)
        if s.done:
            self.state = "done"
            self._release()
            self.photo = None
            self.view.itemconfigure(self.layer, image="")
            self.view.itemconfigure(self.cover, state="normal", text="本批采集完成\n\n镜头已关闭")
            self.counter.configure(text=f"已保存  {s.index} / {len(s.tasks)}")
            self.prompt.configure(text="本批记录已保存")
            self.hint.configure(text=s.path.name)
            self.signal.configure(text="相机关闭")
            self.title.configure(text="本轮结束")
            self.detail.configure(text="已保存关键点与采集报告。没有训练或替换模型。")
            self.summary.configure(text="可退出窗口。")
            self.main.configure(state="normal", text="完成并退出  ↵")
            return
        self.state = "ready"
        self.task = s.task
        self.calibrating = self.task.key in CAL
        self.prepare_pose = self.calibrating or s.schedule_id == FORMAL_SCHEDULE
        self.live = self.phase in PILOT_PHASES and not self.calibrating
        self.counter.configure(text=f"{s.index+1:02d} / {len(s.tasks):02d}   ·   {self.task.seconds:g} 秒")
        self.title.configure(text=self.task.title)
        self.detail.configure(text=self.task.start)
        self.signal.configure(text="仅预览")
        self.prompt.configure(text="按空格准备，倒计时 2 秒")
        if self.calibrating:
            self.hint.configure(text="倒计时内摆好校准手形，保持到结束。")
        elif self.prepare_pose:
            self.hint.configure(text="倒计时内摆好起手姿势。绿字出现后保持，等下一条提示再变换动作。")
        else:
            self.hint.configure(text="从键鼠位置起手。看清提示后再抬手，每次结束都把手放回原位。")
        if self.calibrating:
            summary = "一次只露出指定的手。\n请让手腕和五个指尖完整入镜。"
        else:
            summary = "跟随指令行，蓝字只显示识别结果。" if self.live else "本阶段不显示识别结果。"
            if self.task.cancel:
                summary += "\n看到橙色提示就立即张开五指。"
            if s.heldout:
                summary += "\n本次自动保存，不能重做。"
        self.summary.configure(text=summary)
        self.main.configure(text="准备采集  空格", state="normal")
        self.track.coords(self.bar, 0, 0, 0, 4)

    def retry(self):
        if self.state == "recalibrate" or (self.state == "review" and
                                            (self.calibrating or not self.session.heldout)):
            self.ready()

    def _cue(self, step):
        alert = self.task.cancel and step == 1
        text = self.task.steps[step][1]
        self.prompt.configure(text=text, bg=ALERT if alert else MINT, fg=BASE)
        if self.task.cancel:
            self.hint.configure(text="五指张开后保持至结束。" if alert else "先保持结印，等到橙色提示才松手。")
        else:
            multi = len(self.task.steps) > 1
            self.hint.configure(text=(f"第 {step+1} / {len(self.task.steps)} 步    ·    " if multi else "")
                                + ("保持至本次结束。" if step + 1 == len(self.task.steps) else
                                   "下一条亮色指令出现后再变换动作。"))
        self.root.update_idletasks()
        # Time the actual UI submission, not the scheduled timestamp or the
        # captured frame that caused the change. The first cue defines t=0.
        now = time.monotonic()
        if step == 0:
            self.start = now
        # Keep late submissions as evidence of a stall. The session marks
        # them as missed instructions without truncating their timestamps.
        self.cues.append(round(now-self.start, 6))

    def _begin_sample(self):
        if not self.calibrating:
            config = self.session.tracker_config()
            if not config["ready"]:
                raise ValueError("校准记录不完整，请检查该批次。")
            self.tracker = joint.Tracker(self.w, self.h, config)
        self.main.configure(text="正在采集")
        self.signal.configure(text="等待起手" if self.live else "采集中")
        self._cue(0)
        self.state = "sampling"

    def _feedback(self, t, event):
        if event and event["event"] == "lock" and event["skill"] == "void" and self.task.cancel:
            self._cue(1)
        tr = self.tracker
        name = SKILLS.get(tr.skill, "")
        word = {"waiting": "等待起手", "locked": "已锁定", "active": "正在操控", "cast": "已释放",
                "cancelled": "已取消", "ended": "已收招"}[tr.state]
        if tr.state == "locked" and tr.skill == "void":
            remaining = max(0., joint.VOICE_S - (t - tr.locked_at))
            word = f"锁定  {remaining:.1f} 秒"
        if tr.state == "cancelled" and not tr.skill:
            word = "未锁定"
        if event and event["event"] == "axis":
            x = event["axis"]
            word = (("回正" if not x else ("向右" if x > 0 else "向左") + f"  {abs(x):.0%}")
                    if event["tracked"] else "跟踪暂停")
        self.signal.configure(text=f"{name}  {word}".strip())

    def _sample(self, bgr, captured):
        t = round(captured - self.start, 6)
        if t >= self.task.seconds:
            self._finish()
            return None
        if captured < self.start or (self.rows and self.rows[-1]["t"] >= t):
            return None
        frame, hands, detect_ms = self.detector.detect(bgr)
        row = joint.observation(t, hands)
        # Use the same monotonic clock as the camera. Take the reading before
        # dispatching any prompts, game feedback or preview drawing.
        event = None
        if self.tracker is not None:
            event = self.tracker.push(row)
            row["decision_ms"] = round((time.monotonic() - captured) * 1000, 6)
            if event:
                self.events.append(event)
        row["detect_ms"] = detect_ms
        self.rows.append(row)
        index = len(self.cues)
        if (index < len(self.task.steps) and not (self.live and self.task.cancel)
                and self.task.steps[index][0] <= time.monotonic() - self.start):
            self._cue(index)
        if self.live:
            self._feedback(t, event)
        self.track.coords(self.bar, 0, 0, 544 * t / self.task.seconds, 4)
        if t > .8 and len(self.rows) / t < 15:
            self.summary.configure(text="采集帧率偏低，可能影响锁定。请保留记录，结束后关闭占用资源的程序。")
        if self.calibrating or self.live:
            from ai_backend.vision import draw_hands
            draw_hands(frame, [(p, "") for p, _ in hands], 0)
        return frame

    def tick(self):
        self.timer = None
        try:
            item = self.camera.read()
            if item is None:
                self.close()
                return
            bgr, captured = item
            h, w = bgr.shape[:2]
            if self.state == "sampling" and (w, h) != (self.w, self.h):
                raise RuntimeError("相机分辨率变化，本次已中断。")
            self.w, self.h = w, h
            if self.state == "countdown":
                wait = self.countdown_end - time.monotonic()
                if wait <= 0:
                    self._begin_sample()
                else:
                    prep = self.task.steps[0][1] if self.prepare_pose else "手放回键鼠位置"
                    self.prompt.configure(text=f"准备  {math.ceil(wait)}    {prep}", fg=AMBER)
            frame = self._sample(bgr, captured) if self.state == "sampling" else None
            if self.state in ("done", "closed"):
                return
            if frame is None:
                frame = cv2.flip(bgr, 1)
            image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            image.thumbnail((544, 306))
            self.photo = ImageTk.PhotoImage(image)
            self.view.itemconfigure(self.layer, image=self.photo)
            self.timer = self.root.after(4, self.tick)
        except Exception as exc:
            self.close(exc)

    def _finish(self):
        if not self.rows and not self.calibrating:
            self._save(interrupted=True)
            self.ready()
            return
        if self.tracker is not None:
            last = self.tracker.close(self.task.seconds)
            if last:
                self.events.append(last)
                if self.live:
                    self._feedback(self.task.seconds, last)
        if self.calibrating:
            record = dict(label=self.task.key, width=self.w, height=self.h, rows=self.rows)
            check = joint.calibration(self.session.calibrations() + [record])
            if not check["valid"]:
                self.state = "recalibrate"
                self.prompt.configure(text="校准未通过，按 R 重试", fg=AMBER, bg=PANEL)
                self.signal.configure(text="需要重试")
                self.hint.configure(text=check["note"])
                self.main.configure(text="尚未保存", state="disabled")
                self.other.configure(state="normal")
                return
        elif self.session.heldout:
            self._save()
            self.ready()
            return
        self.state = "review"
        self.prompt.configure(text="采集结束，按回车保存", fg=WHITE, bg=PANEL)
        self.hint.configure(text="仅在做错动作或被打断时重做。识别失败也请保留。")
        if not self.live:
            self.signal.configure(text="校准通过" if self.calibrating else "等待保存")
        self.main.configure(state="normal", text="保存并继续  ↵")
        self.other.configure(state="normal")

    def _save(self, interrupted=False):
        self.state = "saving"
        self.session.commit(self.rows, self.w, self.h, events=self.events, cues=self.cues,
                            interrupted=interrupted)
        self.state = "saved"

    def _release(self):
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.camera:
            self.camera.release()
            self.camera = None
        if self.detector:
            self.detector.close()
            self.detector = None

    def close(self, error=None):
        if self.state == "closed":
            return
        try:
            self._release()
            if self.state == "sampling" and not self.calibrating:
                self._save(interrupted=True)
        except Exception as exc:
            error = exc
        finally:
            self.state = "closed"
            if error:
                messagebox.showerror("采集已停止", str(error), parent=self.root)
            self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="四术式联合手势实验")
    parser.add_argument("--phase", choices=tuple(PHASES), default="pilot")
    args = parser.parse_args()
    MixedLab(args.phase).root.mainloop()


if __name__ == "__main__":
    main()
