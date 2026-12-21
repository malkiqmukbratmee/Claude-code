"""drop.py <draft> <slot,slot,...> — remove photo slots (1-based, timeline order);
each run of removed slots gives its time half to the photo before and half to the one after."""
import importlib.util, sys, json
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1] / "voice-cut"))
import ytf_common
KIT = ytf_common.KIT_DIR
b = ytf_common.load_bridge("bridge")
name, drop = sys.argv[1], sorted({int(x) for x in sys.argv[2].split(",")})
FR = 1_000_000 / 30
def m(d, folder):
    mats = {x["id"]: x for x in d["materials"]["videos"]}
    tr = next(t for t in d["tracks"] if t["type"] == "video" and t.get("flag") == 2
              and any(mats.get(s["material_id"], {}).get("type") == "photo" for s in t["segments"]))
    segs = sorted(tr["segments"], key=lambda s: s["target_timerange"]["start"])
    st = lambda s: s["target_timerange"]["start"]; en = lambda s: st(s) + s["target_timerange"]["duration"]
    def span(s, a, z): s["target_timerange"] = {"start": a, "duration": z - a}; s["source_timerange"]["duration"] = z - a
    runs, cur = [], []
    for k in drop:
        if cur and k == cur[-1] + 1: cur.append(k)
        else:
            if cur: runs.append(cur)
            cur = [k]
    if cur: runs.append(cur)
    for r in runs:
        a, z = st(segs[r[0] - 1]), en(segs[r[-1] - 1])
        prv = segs[r[0] - 2] if r[0] > 1 else None; nxt = segs[r[-1]] if r[-1] < len(segs) else None
        mid = round(round((a + z) / 2 / FR) * FR)
        if prv and nxt: span(prv, st(prv), mid); span(nxt, mid, en(nxt))
        elif prv: span(prv, st(prv), z)
        elif nxt: span(nxt, a, en(nxt))
    gone = {id(segs[k - 1]) for k in drop}
    tr["segments"] = [s for s in segs if id(s) not in gone]
    ds = [s["target_timerange"]["duration"] / 1e6 for s in tr["segments"]]
    print(f"dropped {len(drop)}; photos {len(ds)}; max {max(ds):.2f}s; >6s: {sum(x > 6 for x in ds)}")
import shutil
folder = b.DRAFT_ROOT / name
d = json.loads((folder / "draft_info.json").read_text()); m(d, folder)
(folder / "draft_info.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
(folder / "draft_info.json.bak").unlink(missing_ok=True)
shutil.rmtree(folder / "Timelines", ignore_errors=True)
