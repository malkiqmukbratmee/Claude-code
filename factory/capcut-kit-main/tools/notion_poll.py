"""Проверка на Notion без модел (0 токена): кои видеа имат линк за войс И тъмбнейл.

    uv run --with requests python tools/notion_poll.py [--all]

Ключът е Notion integration token в ~/.config/notion.key (никога не се печата); интеграцията трябва да е
свързана със страницата „Ютуб Продукция“. Без ключ скриптът излиза тихо с код 2.
Чете само страниците, променени след последната проверка (--all: всички), и пази състоянието в
za edit/projects/notion_state.json. Новите готови видеа се добавят в za edit/projects/notion_ready.txt
като ред: канал | заглавие | id на страницата | войс | тъмбнейл[,тъмбнейл2] | Качване.
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

import requests

ZA = Path(__file__).resolve().parents[2]
STATE = ZA / "projects" / "notion_state.json"
READY = ZA / "projects" / "notion_ready.txt"
KEY = Path.home() / ".config" / "notion.key"
API = "https://api.notion.com/v1"
# Канал -> база с видеа (или канална страница, от която се взима базата / подстраниците)
SOURCES = {
    "ПОЛИТИКА": ("page", "3f15db46218880de9867eb1732ff9afe"),
    "БГ ФУТБОЛ": ("page", "3da5db462188800bbcf7cd62e3e14e9c"),
    "ЧАЛГА": ("page", "3f15db462188803c90ccf5f867ffa163"),
    "БИЗНЕС": ("db", "3da5db462188808692b7faa26551c9ac"),
    "РИАЛИТИ": ("db", "3da5db46218880e58732d54c0ae7d5e4"),
    "КОЛИ": ("db", "3da5db462188803e8db7e865f8189692"),
    "ЕВРО ФУТБОЛ": ("db", "40e5db46218880b7b5c5c5716a213011"),
    "ТЕХНОЛОГИИ": ("db", "3da5db4621888095a2dedf886e2877fe"),
    "ФИТНЕС": ("db", "f514ec6634b849beb2921b76ae7555a1"),
    "БОЙНИ": ("page", "3f15db46218880a091dada5beb0ffa22"),
}
DRIVE = re.compile(r"(?:/d/|[?&]id=)([A-Za-z0-9_-]{20,})")
LABEL = re.compile(r"^\s*(войс|тъмб\w*|качване)\s*:?", re.I)


def H(key):
    return {"Authorization": f"Bearer {key}", "Notion-Version": "2022-06-28", "Content-Type": "application/json"}


def get(url, key, **kw):
    r = requests.get(url, headers=H(key), timeout=30, **kw); r.raise_for_status(); return r.json()


def post(url, key, body):
    r = requests.post(url, headers=H(key), json=body, timeout=30); r.raise_for_status(); return r.json()


def children(bid, key):
    out, cur = [], None
    while True:
        j = get(f"{API}/blocks/{bid}/children", key, params={"page_size": 100, **({"start_cursor": cur} if cur else {})})
        out += j["results"]
        if not j.get("has_more"):
            return out
        cur = j["next_cursor"]


def block_text(b):
    t = b.get("type"); v = b.get(t, {}) if t else {}
    txt = "".join(x.get("plain_text", "") for x in v.get("rich_text", []))
    urls = [x.get("href") or "" for x in v.get("rich_text", [])] + [v.get("url", "") or ""]
    for x in v.get("rich_text", []):
        if x.get("type") == "mention" and x.get("mention", {}).get("type") == "link_preview":
            urls.append(x["mention"]["link_preview"].get("url", ""))
    return txt, " ".join(urls) + " " + txt


def parse_page(pid, key):
    found = {"войс": [], "тъмб": [], "качване": ""}
    cur = None
    for b in children(pid, key):
        txt, blob = block_text(b)
        m = LABEL.match(txt)
        if m:
            lab = m.group(1).lower()
            cur = "войс" if lab.startswith("войс") else "качване" if lab.startswith("качване") else "тъмб"
            if cur == "качване":
                found["качване"] = txt.split(":", 1)[-1].strip()
        for fid in DRIVE.findall(blob):
            if cur in ("войс", "тъмб") and fid not in found[cur]:
                found[cur].append(fid)
    return found


def published(page):
    p = page.get("properties", {}).get("Публикуване")
    return bool(p and p.get("checkbox"))


def title(page):
    for v in page.get("properties", {}).values():
        if v.get("type") == "title":
            return "".join(x.get("plain_text", "") for x in v["title"])
    return page.get("id", "")


def pages_of(kind, ident, key, since):
    if kind == "page":  # канална страница: вградена база или подстраници
        dbs, subs = [], []
        for b in children(ident, key):
            if b["type"] == "child_database":
                dbs.append(b["id"])
            elif b["type"] == "child_page":
                subs.append(b["id"])
        for d in dbs:
            yield from pages_of("db", d, key, since)
        for s in subs:
            pg = get(f"{API}/pages/{s}", key)
            if not since or pg["last_edited_time"] >= since:
                yield pg
        return
    body = {"page_size": 100}
    if since:
        body["filter"] = {"timestamp": "last_edited_time", "last_edited_time": {"on_or_after": since}}
    cur = None
    while True:
        if cur:
            body["start_cursor"] = cur
        j = post(f"{API}/databases/{ident}/query", key, body)
        yield from j["results"]
        if not j.get("has_more"):
            return
        cur = j["next_cursor"]


def main():
    if not KEY.exists():
        print("няма ~/.config/notion.key: проверката чака ключ от Георги"); sys.exit(2)
    key = KEY.read_text(encoding="utf-8").strip()
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"since": None, "seen": {}}
    since = None if "--all" in sys.argv else st.get("since")
    start = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:00.000Z")
    new = []
    for ch, (kind, ident) in SOURCES.items():
        try:
            for pg in pages_of(kind, ident, key, since):
                if published(pg):
                    continue
                f = parse_page(pg["id"], key)
                if not (f["войс"] and f["тъмб"]):
                    continue
                sig = f"{f['войс'][0]}|{','.join(f['тъмб'])}"
                if st["seen"].get(pg["id"]) == sig:
                    continue
                st["seen"][pg["id"]] = sig
                new.append(" | ".join([ch, title(pg), pg["id"].replace("-", ""), f["войс"][0], ",".join(f["тъмб"]), f["качване"]]))
        except requests.HTTPError as e:
            print(ch, "грешка", e.response.status_code)
    if new:
        with READY.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(new) + "\n")
    st["since"] = start
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    print("нови готови:", len(new))
    for x in new:
        print(x)


if __name__ == "__main__":
    main()
