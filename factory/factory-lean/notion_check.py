#!/usr/bin/env python3
"""Zero-token Notion scan for the video factory.

Finds, in every channel's content database under the root "Ютуб Продукция" data source:
  new_voice    a page with a link after "Войс:", Обработка and Публикуване unchecked,
               and not already registered locally;
  thumb_ready  a parked page (Обработка ticked, Публикуване unchecked) that now has a "Тъмб:" link.

A page body is read again only when its last_edited_time changed, so a round with nothing new
costs one query per content database and no Claude tokens at all.

  python notion_check.py [--config config.json] [--refresh] [--ack PAGE_ID ...]

Exit code: 0 = work found (JSON on stdout), 1 = nothing to do, 2 = error.
"""
import argparse
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notion_common as N  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DAY = 24 * 3600


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def child_databases(block_id, depth=2):
    ids = []
    for b in N.paged("GET", f"/blocks/{block_id}/children?page_size=100"):
        if b.get("type") == "child_database":
            ids.append(b["id"])
        elif b.get("has_children") and depth > 0 and b.get("type") != "child_page":
            ids.extend(child_databases(b["id"], depth - 1))
    return ids


def discover(root, skip):
    """[{id, channel}] for every content data source in the channel pages of the root data source."""
    sources = []
    for ch in N.paged("POST", f"/data_sources/{root}/query", {}):
        name = N.title_of(ch)
        if name in skip:
            continue
        for db in child_databases(ch["id"]):
            info = N.call("GET", f"/databases/{db}")
            for ds in info.get("data_sources", []):
                sources.append({"id": ds["id"], "channel": name})
    return sources


def known_ids(globs):
    """Page ids (32 hex, no dashes) mentioned in the local registry files."""
    text = []
    for g in globs:
        for p in glob.glob(os.path.expanduser(g), recursive=True):
            try:
                with open(p, encoding="utf-8", errors="ignore") as f:
                    text.append(f.read().replace("-", "").lower())
            except OSError:
                pass
    return "\n".join(text)


def norm(pid):
    return pid.replace("-", "").lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--refresh", action="store_true", help="rediscover the content databases now")
    ap.add_argument("--ack", nargs="*", default=[], help="page ids handed to a worker; skipped until edited again")
    a = ap.parse_args()

    cfg = load_json(a.config, None)
    if not cfg or not cfg.get("root_data_source"):
        raise RuntimeError(f"config missing or without root_data_source: {a.config}")
    state_path = os.path.expanduser(cfg.get("state", "~/.ytf/notion_state.json"))
    st = load_json(state_path, {})
    st.setdefault("pages", {})
    st.setdefault("acked", {})
    p_obr = cfg.get("prop_processing", "Обработка")
    p_pub = cfg.get("prop_published", "Публикуване")

    if a.ack:
        for pid in a.ack:
            cached = st["pages"].get(norm(pid), {})
            st["acked"][norm(pid)] = cached.get("edited", "")
        save_json(state_path, st)
        return 0

    if a.refresh or not st.get("sources") or time.time() - st.get("sources_at", 0) > DAY:
        st["sources"] = discover(cfg["root_data_source"], set(cfg.get("skip_channels", [])))
        st["sources_at"] = time.time()

    known = known_ids(cfg.get("registry_globs", []))
    new_voice, thumb_ready, seen = [], [], set()
    for src in st["sources"]:
        q = {"filter": {"property": p_pub, "checkbox": {"equals": False}}, "page_size": 100}
        for page in N.paged("POST", f"/data_sources/{src['id']}/query", q):
            pid, edited = norm(page["id"]), page.get("last_edited_time", "")
            seen.add(pid)
            c = st["pages"].get(pid)
            if not c or c.get("edited") != edited:
                lines = N.body_lines(page["id"])
                c = {"edited": edited,
                     "voice": N.field(lines, "Войс"),
                     "thumb": N.field(lines, "Тъмб"),
                     "upload": N.field(lines, "Качване"),
                     "error": N.field(lines, "Грешка")}
                st["pages"][pid] = c
            if c.get("error") or st["acked"].get(pid) == edited:
                continue
            item = {"page_id": page["id"], "title": N.title_of(page), "channel": src["channel"],
                    "voice": c["voice"], "thumb": c["thumb"], "upload": c["upload"], "url": page.get("url")}
            processed = N.checkbox(page, p_obr)
            if c["voice"] and not processed and pid not in known:
                new_voice.append(item)
            elif processed and c["thumb"]:
                thumb_ready.append(item)
    # forget pages that were published or deleted
    st["pages"] = {k: v for k, v in st["pages"].items() if k in seen}
    st["acked"] = {k: v for k, v in st["acked"].items() if k in seen}
    save_json(state_path, st)

    # oldest first, as the factory rule says
    new_voice.sort(key=lambda x: st["pages"][norm(x["page_id"])]["edited"])
    print(f"notion_check: {len(st['sources'])} databases, {len(new_voice)} new voice, "
          f"{len(thumb_ready)} thumb ready", file=sys.stderr)
    if not new_voice and not thumb_ready:
        return 1
    json.dump({"new_voice": new_voice, "thumb_ready": thumb_ready}, sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        print(f"notion_check error: {e}", file=sys.stderr)
        sys.exit(2)
