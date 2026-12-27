"""Check one isolated, in-game FocusBench run. Input is a plain text probe.log."""
from pathlib import Path
import re
import sys

def verify_signal(text, layer):
    """Validate the same-frame readings taken around the recognition HUD."""
    readings = re.findall(
        r"sample=(\d+) before=([\d.]+) after=([\d.]+) ratio=([\d.]+) tint=(\w+) layer=(\w+) world=(\d+) ui=(\d+)",
        text)
    if [row[0] for row in readings] != ["1", "2", "3"]:
        raise ValueError(f"Missing {layer} recognition samples {readings}")
    for index, before, after, ratio, tint, actual, world, ui in readings:
        if tint != "False" or layer != actual:
            raise ValueError(f"Unexpected layer or scene tint at sample {index}")
        if float(before) <= 0 or not .995 <= float(after)/float(before) <= 1.005 or not .995 <= float(ratio) <= 1.005:
            raise ValueError(f"Scene brightness changed at sample {index}: {before} -> {after}")
        if int(ui) <= 0 or int(world) <= 0 or abs(int(world)-int(ui)) > 1:
            raise ValueError(f"Unexpected recognition speed at sample {index}: {world}/{ui}")
    return [float(row[3]) for row in readings]

def verify(log):
    text = log.read_text().split("Loaded isolated QA system.")[-1]
    if text.count("tML routed G=True") != 3 or "End, samples=3, active=False" not in text:
        raise ValueError("Keybind or final state failed. Inspect " + str(log))
    ratios = verify_signal(text, "Recognition")
    for stage in (4, 6, 8):
        if f"stage={stage} tint=False" not in text:
            raise ValueError(f"Missing undimmed sample at stage {stage}")
    for label in ("Normal", "Focus", "Restored", "Repeated", "AfterRepeat"):
        line = next(line for line in text.splitlines() if f" {label} seconds=" in line)
        fields = {k:float(v) for k,v in re.findall(r"(\w+)=([0-9.]+)", line)}
        print(line)
        if label in ("Focus", "Repeated") and not 3.90 < fields["seconds"] < 4.25:
            raise ValueError("Unexpected duration")
        for counter in ("world", "players", "npcs", "projectiles"):
            if abs(fields[counter] / fields["ui"] - 1) > 0.035:
                raise ValueError(f"Unexpected {counter} update ratio at {label}")
    print("PASS: binding, normal speed and brightness, repeated G preserves the original timeout", ratios)

if __name__ == "__main__":
    verify(Path(sys.argv[1]))
