"""Install only the playable mod. Run after closing tModLoader."""
from pathlib import Path
import json
import shutil

root = Path(__file__).resolve().parents[1]
src = root / "work/tml-build/Mods/FocusProbe.tmod"
mods = Path.home() / "Library/Application Support/Terraria/tModLoader/Mods"
mods.mkdir(parents=True, exist_ok=True)
dst = mods / src.name
index = mods / "enabled.json"
if index.is_symlink() or dst.is_symlink():
    raise SystemExit("Refusing to replace a symlink in the Mods folder.")
enabled = json.loads(index.read_text(encoding="utf-8-sig")) if index.exists() else []
if not isinstance(enabled, list) or not all(isinstance(name, str) for name in enabled):
    raise SystemExit("Unrecognized enabled.json. No changes made.")
temp = dst.with_suffix(".tmod.focus-tmp")
with src.open("rb") as source, temp.open("xb") as out:
    shutil.copyfileobj(source, out)
temp.replace(dst)
if "FocusProbe" not in enabled:
    enabled.append("FocusProbe")
    update = index.with_suffix(".json.focus-tmp")
    with update.open("x", encoding="utf-8") as out:
        json.dump(enabled, out, ensure_ascii=False, indent=2)
    update.replace(index)
print("Enabled:", dst)
