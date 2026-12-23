"""Render a markdown doc to a styled standalone HTML page.

    uv run --with markdown python attacker/md_to_html.py docs/design-attacker-and-judge.md
Writes the same name with .html next to it. Needs the `markdown` package (not a project dependency, hence --with).
"""
import re
import sys
from pathlib import Path

import markdown

CSS = """body{font:16px/1.55 -apple-system,system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#1d1d1f}
table{border-collapse:collapse;width:100%;margin:1rem 0;font-size:.93rem}td,th{border:1px solid #d0d0d5;padding:.4rem .6rem;text-align:left;vertical-align:top}th{background:#f3f3f6}
code{background:#f3f3f6;padding:.1rem .3rem;border-radius:3px;font-size:.9em}h2{margin-top:2.2rem;border-bottom:1px solid #e0e0e5;padding-bottom:.2rem}h3{margin-top:1.5rem}"""

src = Path(sys.argv[1])
text = src.read_text()
title = re.match(r"# (.+)", text).group(1)
body = markdown.markdown(text, extensions=["tables", "sane_lists"])
out = src.with_suffix(".html")
out.write_text(f'<!DOCTYPE html><html lang=en><head><meta charset=utf-8><title>{title}</title><style>{CSS}</style></head><body>{body}</body></html>')
print("wrote", out, out.stat().st_size, "bytes")
