"""render_gate.py: blocks every render until the cut voice is clean (factory-lean, 05.12 rules).

  uv run --quiet --with numpy python tools/render_gate.py <project folder>     exit 0 = may render, 3 = blocked

Checks (no GPU, a few seconds):
 1. qa/noise_events.json exists and is NOT older than cut_preview.mp3 / timeline_words.json
    (= tools/voice_noise_scan.py was run on the final cut).
 2. no SEVERE event is left: `severe` and not `verify` -> always blocks; `severe` + `verify` (SEVERE?, may be a
    word part) passes only when stage_A.txt has the line "noise scan: ..." (where the check is recorded).
 3. tools/voice_flags.py <project> (retakes, stutters, glued joins, clipped edges, noise) prints CLEAN, or the
    kept lines are explained in qa/flags_accepted.txt that is newer than timeline_words.json.
It is called by make_video.sh and render_long.py before the first render, so the long video and the shorts are
rendered once, on a clean voice.
"""
import json
import subprocess
import sys
from pathlib import Path


def _m(p):
    return p.stat().st_mtime if p.exists() else 0.0


def problems(P):
    P = Path(P)
    out = []
    cut, tw = P / "cut_preview.mp3", P / "timeline_words.json"
    ne = P / "qa" / "noise_events.json"
    if not ne.exists():
        return ["no qa/noise_events.json: run tools/voice_noise_scan.py on cut_preview.mp3 (STAGE-A noise scan)"]
    if _m(ne) + 1 < max(_m(cut), _m(tw)):
        out.append("qa/noise_events.json is older than the cut: re-run voice_noise_scan.py")
    try:
        ev = json.load(open(ne, encoding="utf-8")).get("events", [])
    except (OSError, ValueError) as e:
        return [f"qa/noise_events.json unreadable: {e}"]
    hard = [e for e in ev if e.get("severe") and not e.get("verify")]
    soft = [e for e in ev if e.get("severe") and e.get("verify")]
    if hard:
        out.append("SEVERE noise left at cut seconds: " + ", ".join(str(e.get("cut_start")) for e in hard[:8]))
    if soft:
        sa = P / "stage_A.txt"
        txt = sa.read_text(encoding="utf-8", errors="ignore").lower() if sa.exists() else ""
        if not any(l.strip().startswith("noise scan:") for l in txt.splitlines()):
            out.append(f"{len(soft)} SEVERE? event(s) not verified: write 'noise scan: ...' in stage_A.txt after tx_range checks")
    kit = Path(__file__).resolve().parent
    if not tw.exists():
        out.append("no timeline_words.json: run tools/timeline_words.py after the cut")
    else:
        r = subprocess.run([sys.executable, str(kit / "voice_flags.py"), str(P)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            acc = P / "qa" / "flags_accepted.txt"
            if not (acc.exists() and acc.stat().st_size > 0 and _m(acc) >= _m(tw)):
                lines = [l for l in r.stdout.splitlines() if "|" in l][:6]
                out.append("voice_flags (retakes/noise/joins) not clean; fix, or explain each kept line in "
                           "qa/flags_accepted.txt:\n    " + "\n    ".join(lines))
    return out


def check(P):
    pr = problems(P)
    if pr:
        print("RENDER BLOCKED (voice not clean):", file=sys.stderr)
        for x in pr:
            print(" - " + x, file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    check(sys.argv[1])
    print("render gate: voice clean")
