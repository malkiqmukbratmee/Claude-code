"""recast.py <draft> <plan.json> [--dry] — replace every photo slot with a photo of the
character the words are about. plan.json: {"assign": "<one code per slot>",
"pools": {code: [abs paths in preferred order]}, "bounds": [[a,z],...], "max_merge": 5.5}
Adjacent slots with the same code inside one section are merged while <= max_merge s.
Photos are de-duplicated by phash; a pool reuses a photo only when exhausted, never
within the last 12 slots."""
import importlib.util, json, sys, shutil, hashlib
from pathlib import Path
from PIL import Image
import imagehash
sys.path.append(str(Path(__file__).resolve().parents[1] / "voice-cut"))
import ytf_common
KIT = ytf_common.KIT_DIR
b = ytf_common.load_bridge("bridge")
name, plan = sys.argv[1], json.load(open(sys.argv[2])); dry = "--dry" in sys.argv
codes = plan["assign"].replace(" ", ""); bounds = plan["bounds"]; MM = plan.get("max_merge", 5.5) * 1e6
seen = []; pools = {}
for code, paths in plan["pools"].items():
    out = []
    for p in paths:
        h = imagehash.phash(Image.open(p).convert("RGB"))
        if any(h - x <= 6 for x in seen): continue
        seen.append(h); out.append(p)
    pools[code] = out
def sec(t): return next((i for i, (a, z) in enumerate(bounds) if a - 0.01 <= t < z + 0.01), -1)
report = {}
def m(d, folder):
    mats = {x["id"]: x for x in d["materials"]["videos"]}
    tr = next(t for t in d["tracks"] if t["type"] == "video" and t.get("flag") == 2
              and any(mats.get(s["material_id"], {}).get("type") == "photo" for s in t["segments"]))
    segs = sorted(tr["segments"], key=lambda s: s["target_timerange"]["start"])
    assert len(segs) == len(codes), (len(segs), len(codes))
    st = lambda s: s["target_timerange"]["start"]; du = lambda s: s["target_timerange"]["duration"]
    keep = []
    for s, c in zip(segs, codes):
        if keep and keep[-1][1] == c and sec(st(keep[-1][0]) / 1e6 + .05) == sec(st(s) / 1e6 + .05) \
                and du(keep[-1][0]) + du(s) <= MM:
            p = keep[-1][0]; nd = du(p) + du(s)
            p["target_timerange"]["duration"] = nd; p["source_timerange"]["duration"] = nd
        else:
            keep.append([s, c])
    use = {c: 0 for c in pools}; last = {}
    for k, (s, c) in enumerate(keep):
        pool = pools[c]; i = use[c]
        if i < len(pool): path = pool[i]; use[c] += 1
        else:
            cands = [p for p in pool if k - last.get(p, -99) > 12] or pool
            path = min(cands, key=lambda p: last.get(p, -99))
            report.setdefault("reused", []).append(c)
        last[path] = k
        if not dry:
            src = Path(path); tag = hashlib.md5(str(src).encode()).hexdigest()[:8]
            lp = folder / "Resources" / f"rc-{tag}{src.suffix.lower()}"   # unique: folders reuse names
            if not lp.exists(): shutil.copyfile(src, lp)
            w, h = b.image_size(lp)
            mid = b.uid(); d["materials"]["videos"].append(b.photo_material(mid, lp, w, h))
            s["material_id"] = mid
        report.setdefault("slots", []).append([round(st(s) / 1e6, 2), round(du(s) / 1e6, 2), c, Path(path).parent.name + "/" + Path(path).name])
    tr["segments"] = [s for s, _ in keep]
    need = {}
    for _, c in keep: need[c] = need.get(c, 0) + 1
    print("slots", len(codes), "->", len(keep))
    for c in pools: print(f"  {c}: need {need.get(c,0):3d}  have {len(pools[c]):3d}")
    print("reused:", len(report.get("reused", [])), report.get("reused", []))
if dry:
    d = json.loads((b.DRAFT_ROOT / name / "draft_info.json").read_text()); m(d, b.DRAFT_ROOT / name)
else:
    # edit in place WITHOUT quitting CapCut (the user may have other work open);
    # safe only while this draft is not open in the app
    folder = b.DRAFT_ROOT / name
    d = json.loads((folder / "draft_info.json").read_text()); m(d, folder)
    d["duration"] = max(s["target_timerange"]["start"] + s["target_timerange"]["duration"] for t in d["tracks"] for s in t["segments"])
    (folder / "draft_info.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    (folder / "draft_info.json.bak").unlink(missing_ok=True)
    shutil.rmtree(folder / "Timelines", ignore_errors=True)
json.dump(report, open(sys.argv[2] + ".report.json", "w"), ensure_ascii=False, indent=1)
