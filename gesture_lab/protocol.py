"""Trial schedules and on-screen instructions. A trial is one independent action."""
import random

LABELS = {
    "blue": ("苍", "掌心朝向镜头，五指自然分开，保持手形。"),
    "red_index": ("赫 · 食指版", "食指竖起，其他手指自然收拢。"),
    "red_thumb": ("赫 · 拇指版", "竖起拇指，其余四指收拢。"),
    "void": ("无量空处", "食指和中指交叉，其余手指收拢。"),
    "purple": ("茈 · 弹出", "先捏住，看到「弹出」再快速分开。无需发声。"),
    "pinch_only": ("对照 · 只捏住", "保持茈的准备姿势，全程不弹。"),
    "slow_open": ("对照 · 慢松", "先捏住，看到「慢松」后用约一秒缓慢分开。"),
    "parallel": ("对照 · 并指", "伸直食指和中指并拢，保持平行，避免交叉。"),
    "v": ("对照 · 剪刀手", "食指和中指伸成 V 形，其他手指收拢。"),
    "relaxed": ("对照 · 自然抬手", "手指放松、略弯曲，像平时一样抬起手。"),
    "fist": ("对照 · 拳头", "轻握拳头，拇指放松，保持。"),
    "transition": ("对照 · 经过", "手从键盘上抬起，经过镜头再落下，不停在任何招式上。"),
    "empty": ("对照 · 无手", "双手放在镜头外，保持画面中没有手。"),
}
PHASES = {"pilot": "试采", "train": "训练采样", "val": "验证", "test": "盲测", "recheck": "复核"}
BLUE_LAB = "blue1"
PHASES[BLUE_LAB] = "苍 · 第一轮方向验证"
BLUE2_LAB = "blue2"
BLUE_LABS = (BLUE_LAB, BLUE2_LAB)
PHASES[BLUE2_LAB] = "苍 · 第二轮操控验证"
EXPLORATORY = ("pilot", "recheck", *BLUE_LABS)
RECHECK = ("red_index", "red_thumb", "purple", "pinch_only",
           "purple", "slow_open", "pinch_only", "purple")
DYNAMIC = ("purple", "slow_open")
RED = ("red_index", "red_thumb")
PILOT = ("blue", "red_index", "red_thumb", "void", "parallel", "v",
         "purple", "pinch_only", "slow_open", "relaxed", "transition", "empty",
         "void", "purple", "parallel", "v", "pinch_only", "purple")
FINGERS = {"index": "拇指与食指", "middle": "拇指与中指"}
HANDS = {"Left": "左手", "Right": "右手"}
LEVELS = {"desk": "日常坐姿", "angle": "距离或角度变化", "light": "另一时段或光照", "mixed": "实战混合条件"}


# Versioned, separate experiment. Prior sessions preserve their original protocol.
TURN = "purple2"
TURN_CUE = 1.25
TURN_LENGTH = 4.0
FORMAL = ("train", "val", "test")
CASTS = ("turn_cast", "turn_slow")
TURN_LABELS = {
    "turn_cast": ("茈 · 自然张开", "三指捏合，另两指伸直。提示后自然张开五指，指尖朝屏幕，手掌保持原位。"),
    "turn_slow": ("茈 · 慢慢张开", "三指捏合，另两指伸直。提示后用约一秒完全张开，指尖朝屏幕，手掌保持原位。"),
    "turn_hold": ("对照 · 只蓄力", "三指捏合，无名指和小指伸直。提示后保持原样。"),
    "turn_partial": ("对照 · 只松一点", "三指捏合，另两指伸直。提示后只松开一点，食指和中指仍弯曲。"),
    "turn_lower": ("对照 · 放下手", "三指捏合，另两指伸直。提示后保持捏合，直接放下手离开画面。"),
    "turn_direct": ("对照 · 不蓄力", "从一开始就张开五指，指尖朝屏幕。全程不捏合，保持张开。"),
}
TURN_TRIALS = ("turn_cast","turn_hold","turn_partial","turn_slow","turn_lower",
               "turn_direct","turn_cast","turn_partial","turn_hold","turn_slow",
               "turn_direct","turn_lower","turn_cast")
TURN_ACTIONS = {
    "turn_cast":"自然张开五指，指尖朝屏幕",
    "turn_slow":"慢慢张开到位，指尖朝屏幕",
    "turn_hold":"继续捏住，不松开",
    "turn_partial":"只松一点，食指中指保持弯曲",
    "turn_lower":"保持捏合，直接放下手",
    "turn_direct":"保持全开，指尖朝屏幕",
}
TRI = "拇、食、中指捏合"
PHASES[TURN] = "茈 · 指尖实验"
EXPLORATORY += (TURN,)
LABELS.update(TURN_LABELS)

# Independent replication of the two speeds plus four ordinary movements.
THIRD = "purple3"
IDLE_ACTIONS = {"idle_lift": "放松抬手，停在画面里", "idle_pass": "自然经过，再放下手"}
NO_CHARGE = ("turn_direct", *IDLE_ACTIONS)
THIRD_TRIALS = (
    "turn_cast", "turn_hold", "idle_lift", "turn_partial", "turn_slow",
    "turn_lower", "turn_direct", "idle_pass", "turn_cast", "turn_partial",
    "turn_hold", "idle_pass", "turn_slow", "turn_direct", "turn_lower",
    "idle_lift", "turn_cast",
)
PHASES[THIRD] = "茈 · 第三轮验证"
EXPLORATORY += (THIRD,)
LABELS.update({
    "idle_lift": ("对照 · 自然抬手", "左手放在键盘上。提示后自然抬起，手指放松，不捏合，停在画面内。"),
    "idle_pass": ("对照 · 经过镜头", "左手放在键盘上。提示后自然经过镜头再放下，不停留，不捏合。"),
})


# The wrist experiment is separate from the historical static red labels.
RED_LAB = "red1"
RED_CASTS = ("wrist_cast", "wrist_slow")
RED_NO_CHARGE = ("wrist_direct", "wrist_front", "wrist_thumb", *IDLE_ACTIONS)
RED_TRIALS = (
    "wrist_cast", "wrist_hold", "wrist_direct", "wrist_partial", "wrist_slow",
    "wrist_curl", "idle_lift", "wrist_lower", "wrist_cast", "wrist_thumb",
    "wrist_side", "wrist_hold", "wrist_slow", "wrist_front", "wrist_partial",
    "idle_pass", "wrist_cast",
)
PHASES[RED_LAB] = "赫 · 第一轮验证"
EXPLORATORY += (RED_LAB,)
LABELS.update({
    "wrist_cast": ("赫 · 自然转腕", "食指始终伸直。提示后自然转腕，指向屏幕并稍停。手臂基本不动。"),
    "wrist_slow": ("赫 · 慢速转腕", "食指始终伸直。提示后慢慢转腕，指向屏幕并稍停。手臂基本不动。"),
    "wrist_hold": ("对照 · 只蓄力", "保持手背朝镜头，只竖食指，直到采样结束。"),
    "wrist_partial": ("对照 · 转到一半", "提示后向屏幕方向转约一半就停下，食指仍斜向上。"),
    "wrist_curl": ("对照 · 只弯食指", "提示后只把食指弯下来，手腕和手掌保持原位。"),
    "wrist_side": ("对照 · 向侧面偏", "提示后向左或右侧轻偏，手背仍朝镜头，食指不指向屏幕。"),
    "wrist_lower": ("对照 · 直接放下", "提示后保持竖食指，直接把左手放下，离开画面。"),
    "wrist_direct": ("对照 · 直接指屏幕", "从倒计时起食指就指向屏幕，保持到结束。跳过竖指蓄力。"),
    "wrist_thumb": ("对照 · 拇指外张", "手背朝镜头，食指向上，拇指外张成 L 形。提示后保留 L 形并转腕指向屏幕。"),
    "wrist_front": ("对照 · 掌心朝镜头", "全程掌心朝镜头，只竖食指，保持手形。"),
})
RED_PREP = {
    "wrist_direct": "直接指向屏幕，保持",
    "wrist_thumb": "手背朝镜头，拇指外张成 L 形",
    "wrist_front": "掌心朝镜头，只竖食指",
    **dict.fromkeys(IDLE_ACTIONS, "左手留在键盘上"),
}
RED_ACTIONS = {
    "wrist_cast": "自然转腕，食指指向屏幕",
    "wrist_slow": "慢慢转腕，食指指向屏幕",
    "wrist_hold": "继续竖食指，手腕不动",
    "wrist_partial": "只转一半，斜向上停住",
    "wrist_curl": "手腕不动，只弯食指",
    "wrist_side": "向侧面轻偏，手背仍朝镜头",
    "wrist_lower": "保持竖食指，直接放下手",
    "wrist_direct": "保持指向屏幕",
    "wrist_thumb": "保持 L 形，转腕指向屏幕",
    "wrist_front": "保持掌心朝镜头，食指向上",
    **IDLE_ACTIONS,
}


# Side-on left hand. The former back-to-camera motion is a control only.
RED2_LAB = "red2"
RED2_CASTS = ("side_cast", "side_slow")
RED2_NO_CHARGE = ("side_direct", "side_legacy", "side_purple", *IDLE_ACTIONS)
RED2_TRIALS = (
    "side_cast", "side_hold", "side_legacy", "side_partial", "side_slow",
    "side_curl", "idle_lift", "side_lower", "side_cast", "side_direct",
    "side_purple", "side_hold", "side_slow", "side_legacy", "side_partial",
    "idle_pass", "side_cast",
)
PHASES[RED2_LAB] = "赫 · 第二轮侧立验证"
EXPLORATORY += (RED2_LAB,)
LABELS.update({
    "side_cast": ("赫 · 侧立自然转腕", "左手侧立，只竖食指。绿字后自然转腕，食指伸直指向屏幕，稍停。"),
    "side_slow": ("赫 · 侧立慢速转腕", "左手侧立，只竖食指。绿字后慢慢转腕，食指伸直指向屏幕，稍停。"),
    "side_hold": ("对照 · 只蓄力", "左手侧立，只竖食指。保持到结束，手腕不动。"),
    "side_partial": ("对照 · 转到一半", "从侧立竖食指开始。绿字后只转到一半，食指斜向上停住。"),
    "side_curl": ("对照 · 只弯食指", "左手侧立，竖食指。绿字后只弯食指，手腕保持原位。"),
    "side_lower": ("对照 · 直接放下", "左手侧立。绿字后保持竖食指，直接放下手离开画面。"),
    "side_direct": ("对照 · 直接指屏幕", "倒计时内食指就指向屏幕，保持到结束。跳过竖指蓄力。"),
    "side_legacy": ("对照 · 旧版赫", "本次手背正对镜头，竖食指。绿字后照第一轮的方式转腕指向屏幕。"),
    "side_purple": ("对照 · 茈完整释放", "拇、食、中指捏合，另两指伸直。绿字后五指完全张开，指尖朝屏幕，手掌不转。"),
})
RED2_PREP = {
    "side_direct": "食指直接指向屏幕",
    "side_legacy": "旧版起手，手背正对镜头",
    "side_purple": "茈，三指捏合，另两指伸直",
    **dict.fromkeys(IDLE_ACTIONS, "左手留在键盘上"),
}
RED2_ACTIONS = {
    "side_cast": "自然转腕，食指指向屏幕",
    "side_slow": "慢慢转腕，食指指向屏幕",
    "side_hold": "保持侧立，食指向上",
    "side_partial": "只转一半，斜向上停住",
    "side_curl": "手腕不动，只弯食指",
    "side_lower": "保持竖食指，放下手",
    "side_direct": "继续指向屏幕",
    "side_legacy": "按旧版转腕，指向屏幕",
    "side_purple": "手掌不动，五指完全张开",
    **IDLE_ACTIONS,
}


# Repeat the control mix with a frozen, separately recorded tolerance rule.
RED3_LAB = "red3"
RED4_LAB = "red4"
# Trial numbers below are one-based. Height is a prompt only, never a model input.
RED4_TRIALS = ("side_cast", "side_hold", "side_cast", "side_lower",
               "side_partial", "side_slow", "side_direct", "side_lower")
RED4_LOW = (2, 3, 5, 6, 8)
SIDE_LABS = (RED2_LAB, RED3_LAB, RED4_LAB)
RED_LABS = (RED_LAB, *SIDE_LABS)
PHASES[RED3_LAB] = "赫 · 第三轮蓄力验证"
PHASES[RED4_LAB] = "赫 · 第四轮腕点验证"
EXPLORATORY += (RED3_LAB, RED4_LAB)

VOID_LAB = "void1"
VOID2_LAB = "void2"
VOID3_LAB = "void3"
VOID_LABS = (VOID_LAB, VOID2_LAB, VOID3_LAB)
PHASES[VOID_LAB] = "无量空处 · 第一轮结印验证"
PHASES[VOID2_LAB] = "无量空处 · 第二轮侧掌验证"
PHASES[VOID3_LAB] = "无量空处 · 第三轮持续结印验证"
EXPLORATORY += VOID_LABS


def schedule(phase, red, seed, *, legacy=False):
    if phase not in PHASES or red not in RED:
        raise ValueError("未知阶段或赫的手形")
    if phase == VOID3_LAB:
        from .void3_trial import TRIALS
        return list(TRIALS)
    if phase in VOID_LABS:
        from .void_trial import TRIALS, TRIALS2
        return list(TRIALS2 if phase == VOID2_LAB else TRIALS)
    if phase in BLUE_LABS:
        from .blue_trial import TRIALS
        return list(TRIALS)
    if phase == RED4_LAB:
        return list(RED4_TRIALS)
    if phase in SIDE_LABS:
        return list(RED2_TRIALS)
    if phase == RED_LAB:
        return list(RED_TRIALS)
    if phase == THIRD:
        return list(THIRD_TRIALS)
    if phase == TURN:
        return list(TURN_TRIALS)
    if phase == "pilot":
        return list(PILOT)
    if phase == "recheck":
        return list(RECHECK)
    n = {"train": 5, "val": 4, "test": 6}[phase]
    other = RED[1 - RED.index(red)]
    if legacy:
        # Keep old two-finger manifests reproducible, including shuffle order.
        controls = ["pinch_only", "slow_open", "parallel", "v", other, "relaxed",
                    "transition", "fist", "pinch_only", "slow_open"]
        trials = [red, "blue", "void", "purple"] * n
    else:
        controls = ["turn_hold", "turn_partial", "parallel", "v", other, "relaxed",
                    "transition", "fist", "turn_lower", "turn_direct"]
        trials = [red, "blue", "void"] * n + [CASTS[i % 2] for i in range(n)]
    if phase in ("val", "test"):
        controls += ["parallel", "empty"]
    if phase == "test":
        controls += ["v", "transition", "empty", "relaxed"]
    trials += controls
    rng = random.Random(seed)
    for _ in range(500):
        rng.shuffle(trials)
        if all(a != b for a,b in zip(trials, trials[1:])):
            break
    return trials


def expected(label, phase, red):
    if phase in VOID_LABS:
        if label not in schedule(phase, red, 0):
            raise ValueError(label)
        return None
    if phase in BLUE_LABS:
        from .blue_trial import TRIALS
        if label not in TRIALS:
            raise ValueError(label)
        return None
    if label not in LABELS:
        raise ValueError(label)
    if phase in EXPLORATORY:
        return None
    if label == red:
        return "red"
    if label in CASTS:
        return "purple"
    return label if label in ("blue", "void", "purple") else "none"


def duration(phase, label):
    if phase in VOID_LABS:
        from .void_trial import CAL, CAL_SECONDS
        if label == CAL:
            return CAL_SECONDS
        return TURN_CUE + TURN_LENGTH if phase == VOID3_LAB else TURN_LENGTH
    if phase in BLUE_LABS:
        from .blue_trial import seconds
        return seconds(label,second=phase==BLUE2_LAB)
    if phase in (TURN, THIRD, *RED_LABS) or label in TURN_LABELS:
        return TURN_LENGTH
    if phase in ("val", "test"):
        return 4.0
    if label in (*DYNAMIC, "pinch_only", "transition"):
        return 2.8
    return 1.8


def direction(phase, label, t):
    """Return visible prompt; t is seconds since the recording cue."""
    if phase == VOID3_LAB:
        from .void3_trial import instruction
        return instruction(label,t)
    if phase in VOID_LABS:
        from .void_trial import instruction
        return instruction(label,t,second=phase==VOID2_LAB)
    if phase in BLUE_LABS:
        from .blue_trial import instruction
        return instruction(label,t,second=phase==BLUE2_LAB)
    if phase in SIDE_LABS:
        if t < TURN_CUE:
            return RED2_PREP.get(label, "小指侧靠屏幕，食指向上")
        return RED2_ACTIONS[label]
    if phase == RED_LAB:
        if t < TURN_CUE:
            return RED_PREP.get(label, "手背朝镜头，只竖食指")
        return RED_ACTIONS[label]
    if phase == THIRD and label in IDLE_ACTIONS:
        return "左手留在键盘上" if t < TURN_CUE else IDLE_ACTIONS[label]
    if label in TURN_LABELS:
        if phase in ("val", "test"):
            return "从键鼠位置起手，完成本次动作"
        if t < TURN_CUE:
            return "保持张开，不捏合" if label=="turn_direct" else "三指捏合，另两指伸直"
        return TURN_ACTIONS[label]
    if phase in ("val", "test"):
        return {"purple":"自然完成一次捏合和弹出", "slow_open":"捏合后缓慢松开",
                "pinch_only":"只捏合，不弹", "empty":"双手留在画外"}.get(label, "现在自然完成动作")
    if label in DYNAMIC:
        if t < .95:
            return "先捏住，等待提示"
        return "弹出 · 只弹一次" if label == "purple" else "慢松 · 用约一秒"
    return {"transition": "自然经过，随后放下", "empty": "双手留在画外",
            "pinch_only": "捏住不弹"}.get(label, "保持手形")


