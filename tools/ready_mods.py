"""Use the local prebuilt set only if every mod, source and tML input still matches."""
from hashlib import file_digest
from pathlib import Path
import json
import os
import sys

ROOT=Path(__file__).resolve().parents[1]
READY=ROOT/"work/ready"
INDEX=READY/"build.json"
MODS=("FocusProbe", "RoofDuel", "FocusBench")


def digest(p):
    with p.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def current():
    game=Path(os.environ["TMLHome"])
    items={"tML/"+k:digest(game/k) for k in ("tModLoader.dll","tModLoader.runtimeconfig.json","tMLMod.targets")}
    for mod in MODS:
        name=mod+".tmod"
        f=READY/name
        if f.is_symlink():raise ValueError(name)
        items[name]=digest(f)
    for name in ("FocusProbe","RoofDuel","tests/FocusBench"):
        for p in (ROOT/name).rglob("*"):
            rel=p.relative_to(ROOT)
            if any(n.startswith(".") or n in ("obj","bin") for n in rel.parts) or not p.is_file():
                continue
            items[rel.as_posix()]=digest(p)
    return items


def matches():
    try:
        return (INDEX.is_file() and not INDEX.is_symlink()
                and json.loads(INDEX.read_text(encoding="utf-8"))==current())
    except (KeyError,OSError,ValueError):
        return False


if __name__=="__main__":
    if sys.argv[1:]==["--record"]:
        with INDEX.open("x",encoding="utf-8") as dst:
            json.dump(current(),dst,indent=2,sort_keys=True)
    elif sys.argv[1:]==["--refresh"]:
        from tempfile import NamedTemporaryFile
        with NamedTemporaryFile(dir=READY,mode="w",delete=False,encoding="utf-8") as dst:
            json.dump(current(),dst,indent=2,sort_keys=True)
        Path(dst.name).replace(INDEX)
    elif sys.argv[1:]:
        raise SystemExit(2)
    raise SystemExit(0 if matches() else 1)
