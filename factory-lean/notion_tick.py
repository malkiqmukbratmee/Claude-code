#!/usr/bin/env python3
"""Tick Notion stages and write the upload lines of one video page, without Claude.

  python notion_tick.py PAGE_ID [--tick "Войс,Тъмбнейл,Обработка"] [--upload "06.12.2026 17:00"]
                                [--youtube URL] [--error "reason"] [--clear-error]

--tick       checkbox properties to tick (names must exist on the page and be checkboxes)
--upload     sets the body line "Качване: <value>" (updates it, or appends one)
--youtube    sets the body line "YouTube: <url>" (updates it, or appends one)
--error      sets "Грешка: <reason>"; notion_check.py skips pages with this line until it is removed
--clear-error removes the "Грешка:" line again
Every other property and body line stays as it is. Prints one line: done, or the error (exit 1).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notion_common as N  # noqa: E402


def para(text):
    return {"object": "block", "type": "paragraph",
            "paragraph": {"rich_text": [{"type": "text", "text": {"content": text}}]}}


def set_line(page_id, lines, label, value, after=None):
    """Replace the first top-level text block starting with `label:`, or append a paragraph."""
    text = f"{label}: {value}"
    for b, txt, _links in lines:
        if txt.strip().lower().startswith(label.lower()):
            t, _rich = N.block_rich(b)
            N.call("PATCH", f"/blocks/{b['id']}",
                   {t: {"rich_text": [{"type": "text", "text": {"content": text}}]}})
            return b["id"]
    body = {"children": [para(text)]}
    if after:
        body["after"] = after
    r = N.call("PATCH", f"/blocks/{page_id}/children", body)
    res = r.get("results") or []
    return res[0]["id"] if res else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("page_id")
    ap.add_argument("--tick", default="")
    ap.add_argument("--upload")
    ap.add_argument("--youtube")
    ap.add_argument("--error")
    ap.add_argument("--clear-error", action="store_true")
    a = ap.parse_args()

    page = N.call("GET", f"/pages/{a.page_id}")
    props = page.get("properties") or {}
    names = [n.strip() for n in a.tick.split(",") if n.strip()]
    bad = [n for n in names if (props.get(n) or {}).get("type") != "checkbox"]
    if bad:
        raise RuntimeError("not checkbox properties on this page: " + ", ".join(bad))
    if names:
        N.call("PATCH", f"/pages/{a.page_id}", {"properties": {n: {"checkbox": True} for n in names}})

    lines = None
    if a.upload or a.youtube or a.error or a.clear_error:
        # top level only: the lines we write are top-level paragraphs
        lines = N.body_lines(a.page_id, depth=0)
    up_id = None
    if a.upload:
        up_id = set_line(a.page_id, lines, "Качване", a.upload)
    if a.youtube:
        set_line(a.page_id, lines, "YouTube", a.youtube, after=up_id)
    if a.error:
        set_line(a.page_id, lines, "Грешка", a.error, after=up_id)
    if a.clear_error:
        for b, txt, _l in lines:
            if txt.strip().lower().startswith("грешка"):
                N.call("DELETE", f"/blocks/{b['id']}")
    print("done:", N.title_of(page), "| ticked:", ", ".join(names) or "-")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}")
        sys.exit(1)
