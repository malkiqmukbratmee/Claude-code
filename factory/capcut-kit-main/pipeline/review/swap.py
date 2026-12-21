"""swap.py <draft> slot=path [slot=path ...] — put a different photo into timeline slots
(1-based), editing the draft file in place without quitting CapCut."""
import importlib.util, json, sys, shutil, hashlib
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1] / "voice-cut"))
import ytf_common
KIT = ytf_common.KIT_DIR
b = ytf_common.load_bridge("bridge")
name = sys.argv[1]; folder = b.DRAFT_ROOT / name
d = json.loads((folder / "draft_info.json").read_text())
mats = {x["id"]: x for x in d["materials"]["videos"]}
tr = next(t for t in d["tracks"] if t["type"] == "video" and t.get("flag") == 2
          and any(mats.get(s["material_id"], {}).get("type") == "photo" for s in t["segments"]))
segs = sorted(tr["segments"], key=lambda s: s["target_timerange"]["start"])
for arg in sys.argv[2:]:
    k, p = arg.split("=", 1); src = Path(p)
    lp = folder / "Resources" / f"rc-{hashlib.md5(str(src).encode()).hexdigest()[:8]}{src.suffix.lower()}"
    if not lp.exists(): shutil.copyfile(src, lp)
    w, h = b.image_size(lp); mid = b.uid()
    d["materials"]["videos"].append(b.photo_material(mid, lp, w, h)); segs[int(k) - 1]["material_id"] = mid
    print("slot", k, "->", src.parent.name + "/" + src.name)
(folder / "draft_info.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
(folder / "draft_info.json.bak").unlink(missing_ok=True)
shutil.rmtree(folder / "Timelines", ignore_errors=True)
