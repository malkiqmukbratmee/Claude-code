"""Shared Notion REST helpers for the factory scripts (no Claude, no tokens).

Token: env NOTION_TOKEN, or the first line of ~/.config/notion.key.
API version 2025-09-03 (databases hold data sources).
Only the Python standard library is used.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API = os.environ.get("NOTION_API", "https://api.notion.com/v1")
VERSION = "2025-09-03"
URL_RE = re.compile(r"https?://\S+")


def token():
    t = os.environ.get("NOTION_TOKEN", "").strip()
    if not t:
        p = os.path.expanduser("~/.config/notion.key")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                t = f.readline().strip()
    if not t:
        raise RuntimeError("NOTION_TOKEN is not set and ~/.config/notion.key is missing")
    return t


def call(method, path, body=None, tries=6):
    """One Notion request. Waits out 429 and 5xx (Retry-After), raises on other errors."""
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(tries):
        req = urllib.request.Request(API + path, data=data, method=method, headers={
            "Authorization": "Bearer " + token(),
            "Notion-Version": VERSION,
            "Content-Type": "application/json",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                time.sleep(0.34)  # stay under ~3 requests/s
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                wait = float(e.headers.get("Retry-After") or 2 ** attempt)
                time.sleep(min(wait, 60))
                continue
            raise RuntimeError(f"Notion {method} {path}: HTTP {e.code} {e.read()[:300]!r}") from None
        except urllib.error.URLError:
            if attempt < tries - 1:
                time.sleep(2 ** attempt)
                continue
            raise


def paged(method, path, body=None):
    """Yield every result of a paginated list or query."""
    cursor = None
    while True:
        if method == "GET":
            sep = "&" if "?" in path else "?"
            r = call("GET", path + (f"{sep}start_cursor={cursor}" if cursor else ""))
        else:
            b = dict(body or {})
            if cursor:
                b["start_cursor"] = cursor
            r = call(method, path, b)
        yield from r.get("results", [])
        if not r.get("has_more"):
            return
        cursor = r.get("next_cursor")


def plain(rich):
    return "".join(x.get("plain_text", "") for x in rich or [])


def hrefs(rich):
    out = []
    for x in rich or []:
        h = x.get("href")
        if not h:
            h = ((x.get("text") or {}).get("link") or {}).get("url")
        if not h and x.get("type") == "mention":
            h = ((x.get("mention") or {}).get("link_mention") or {}).get("href")
        if h:
            out.append(h)
    return out


def block_rich(block):
    """(type, rich_text) of a text block, or (type, None)."""
    t = block.get("type")
    v = block.get(t) or {}
    return t, v.get("rich_text") if isinstance(v, dict) else None


def title_of(page):
    for v in (page.get("properties") or {}).values():
        if v.get("type") == "title":
            return plain(v.get("title"))
    return ""


def checkbox(page, name):
    p = (page.get("properties") or {}).get(name) or {}
    return bool(p.get("checkbox")) if p.get("type") == "checkbox" else None


def body_lines(page_id, depth=2):
    """[(block, text, links)] for the text blocks of a page, nested blocks up to `depth`."""
    out = []
    for b in paged("GET", f"/blocks/{page_id}/children?page_size=100"):
        t, rich = block_rich(b)
        if rich is not None:
            txt = plain(rich)
            out.append((b, txt, hrefs(rich) + URL_RE.findall(txt)))
        if b.get("has_children") and depth > 0 and t not in ("child_page", "child_database"):
            out.extend(body_lines(b["id"], depth - 1))
    return out


def field(lines, label):
    """Value after `label:` (e.g. Войс) in the page body: the first link, else the text."""
    for _b, txt, links in lines:
        s = txt.strip()
        if s.lower().startswith(label.lower()):
            rest = s[len(label):].lstrip(" :").strip()
            if links:
                return links[0]
            return rest or None
    return None
