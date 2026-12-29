"""Read-only presentation cues. No camera, classifier, protocol or scoring writes."""
import math
from weakref import ref
from .session import TRIALS
from ai_backend.gesture_link import NAMES, POWER_MS

# Show the requested starting pose before G. During an active request display
# the observed lock, never a presumed successful recognition.
START = (
    "双手离开画面，按 G 后保持 4 秒",
    "左手侧掌竖食指，按 G 后等锁定",
    "左掌向上捏合，按 G 后等满蓄",
    "右手握拳，按 G 后等锁定再张掌",
    "右手侧掌交叉双指，按 G 后保持",
    "右手交叉双指，锁定就摊开五指",
    "左手捏合，刚锁定就立刻张手",
    "右手五指分开，按 G 后保持 4 秒",
    "右手握拳，锁定后正对镜头张掌",
    "右手侧掌并拢双指，按 G 后保持",
)


class Cues:
    def __init__(self):
        self.request = None
        self.signs = set()
        self.still = self.previous = None

    def steering(self, req, check):
        if self.request is None or self.request() is not req:
            self.request = ref(req)
            self.signs.clear()
            self.still = self.previous = None
        t = req.last_frame
        if self.previous is not None and t - self.previous > .100001:
            self.still = None
        self.previous = t
        if not req.tracked:
            self.still = None
            return "右手张掌回到镜头内，手腕摆正"
        if req.axis:
            self.signs.add(1 if req.axis > 0 else -1)
            self.still = None
        elif self.still is None:
            self.still = t
        if check == "steer" and len(self.signs) < 2:
            return "手腕向另一侧倾斜" if self.signs else "张掌，手腕先向左倾斜"
        if check in ("still", "steer"):
            target = 1.0 if check == "still" else .55
            if self.still is None:
                return "手腕回正，让蓝球停住"
            if t - self.still < target:
                return "保持回正，先别握拳"
            return "现在握拳收招，手留在镜头内"
        return "左右倾斜控向，回正停住，握拳收招"

    def message(self, link, mode):
        req = link.current
        guided = mode in ("guide", "film")
        n = link.rounds if req else link.rounds + 1
        item = TRIALS[n-1] if guided and 1 <= n <= len(TRIALS) else None
        check = item.check if item else None
        index = f"{n:02} / {len(TRIALS)}" if item else ("完成" if guided else "实时")
        title = item.title if item else "自由施法"
        instruction = START[n-1] if item else ("按 K 挑战，或退出游戏结束" if guided else "按 G 开始识别，按 V 切换近远程")
        if not req:
            return title, instruction, index
        if req.locked_ms is None:
            if check in ("timeout", "other"):
                remaining = max(0., req.deadline - link.clock())
                pose = "手放在画面外" if check == "timeout" else "五指张开，保持入镜"
                instruction = f"{pose}  ·  再等 {math.ceil(remaining*10)/10:.1f} 秒"
            elif not item:
                instruction = "把一只手完整放入画面，保持起手"
            else:
                instruction = instruction.replace("按 G 后", "")
            return title, instruction, index
        skill = req.tracker.skill
        elapsed = max(0., req.last_frame*1000 - req.locked_ms)
        title = NAMES[skill] + ("  ·  已锁定" if req.blue_ms is None else "  ·  操控中")
        if skill == "void":
            if check == "cancel":
                instruction = "现在摊开五指，保留手掌在画面中"
            else:
                # The timer is advisory only. Even at zero the tracker needs
                # a valid final pair and an actual CAST before showing success.
                rest = math.ceil(max(0., POWER_MS["void"] - elapsed)/100)/10
                instruction = f"别松手  ·  继续结印 {rest:.1f} 秒" if rest else "继续保持，等领域展开"
        elif skill == "purple":
            if check == "quick":
                instruction = "现在张开五指！手掌保持向上"
            elif elapsed < POWER_MS["purple"]:
                instruction = "保持捏合，等待紫核成形"
            else:
                instruction = "已满蓄  ·  现在张开五指"
        elif skill == "red":
            instruction = "转腕，让食指指向屏幕"
        elif skill == "blue":
            instruction = ("向镜头张掌，手腕先摆正" if req.blue_ms is None
                           else self.steering(req, check))
        return title, instruction, index
