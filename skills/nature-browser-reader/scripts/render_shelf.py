"""Build a bookshelf page (index.html) that lists every reader HTML in a folder."""

import argparse
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import quote

DATA = re.compile(r'<script type="application/json" id="reader-data">(.*?)</script>', re.S)

STYLE = """
:root { --bg:#f3f1ec; --card:#fff; --ink:#1d2330; --muted:#596170; --line:#e4e1d9; --accent:#2b4c7e; --soft:#e9eef7;
  --sans: system-ui, -apple-system, "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif;
  --serif: "Source Serif 4", Georgia, "Noto Serif CJK SC", "Songti SC", serif; }
@media (prefers-color-scheme: dark) { :root { --bg:#14171c; --card:#1f242c; --ink:#dfe4ec; --muted:#a5adba; --line:#2f3540; --accent:#8fb3f0; --soft:#243149; } }
* { box-sizing: border-box; } body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.6 var(--sans); }
header { display:flex; align-items:center; gap:12px; padding:14px clamp(16px,4vw,48px); border-bottom:1px solid var(--line); background:var(--card); }
.badge { padding:4px 10px; border-radius:999px; background:var(--accent); color:#fff; font-size:.7rem; font-weight:800; letter-spacing:.06em; }
h1 { margin:0; font-size:1.05rem; } .count { margin-left:auto; color:var(--muted); font-size:.82rem; }
.tools { display:flex; gap:8px; flex-wrap:wrap; padding:16px clamp(16px,4vw,48px) 0; max-width:1200px; margin:auto; }
.tools input, .tools select { padding:7px 10px; border:1px solid var(--line); border-radius:8px; background:var(--card); color:var(--ink); font:inherit; font-size:.86rem; }
.tools input { flex:1; min-width:200px; }
main { display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:14px; padding:16px clamp(16px,4vw,48px) 48px; max-width:1200px; margin:auto; }
.book { display:flex; flex-direction:column; gap:6px; padding:16px 18px; border:1px solid var(--line); border-left:4px solid var(--accent); border-radius:9px; background:var(--card); color:inherit; text-decoration:none; }
.book:hover { box-shadow:0 4px 18px rgba(0,0,0,.08); }
.venue { color:var(--accent); font-size:.7rem; font-weight:750; letter-spacing:.03em; text-transform:uppercase; }
.title { font:700 1.02rem/1.35 var(--serif); } .zh { color:var(--muted); font-size:.86rem; }
.authors { color:var(--muted); font-size:.76rem; }
.meta { display:flex; gap:10px; align-items:center; margin-top:auto; padding-top:8px; font-size:.74rem; color:var(--muted); }
.bar { flex:1; height:4px; border-radius:4px; background:var(--line); overflow:hidden; } .bar span { display:block; height:100%; background:var(--accent); }
.empty { color:var(--muted); }
"""

SCRIPT = """
const books = [...document.querySelectorAll('.book')];
function read(key, fallback) { try { const v = localStorage.getItem(key); return v === null ? fallback : JSON.parse(v); } catch { return fallback; } }
for (const book of books) {
  const key = 'nature-browser-reader:' + book.dataset.key + ':';
  const progress = Number(read(key + 'progress', 0)) || 0;
  const notes = (read(key + 'notes', []) || []).length;
  const marks = (read(key + 'highlights', []) || []).length;
  book.dataset.progress = progress;
  book.querySelector('.bar span').style.width = (progress * 100).toFixed(1) + '%';
  book.querySelector('.stat').textContent = `已读 ${Math.round(progress * 100)}% · 笔记 ${notes} · 划线 ${marks}`;
}
const q = document.getElementById('q'), sort = document.getElementById('sort'), main = document.querySelector('main');
function apply() {
  const term = q.value.trim().toLowerCase();
  for (const book of books) book.hidden = term && !book.dataset.search.includes(term);
  const by = sort.value;
  const sorted = [...books].sort((a, b) => by === 'year' ? (b.dataset.year || 0) - (a.dataset.year || 0)
    : by === 'progress' ? b.dataset.progress - a.dataset.progress : a.dataset.title.localeCompare(b.dataset.title));
  main.append(...sorted);
}
q.addEventListener('input', apply); sort.addEventListener('change', apply);
"""


def scan(folder, output):
    books = []
    for path in sorted(folder.rglob("*.html")):
        if path.resolve() == output.resolve():
            continue
        try:
            html = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if 'name="generator" content="nature-browser-reader"' not in html:
            continue
        match = DATA.search(html)
        if not match:
            continue
        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        paper = data.get("paper") or {}
        books.append({"href": path.relative_to(output.parent).as_posix(), "key": data.get("paperKey", ""), **paper})
    return books


def render(books, title):
    cards = []
    for book in books:
        heading = book.get("title") or book.get("title_zh") or book["href"]
        authors = book.get("authors") or []
        shown = ", ".join(authors[:4]) + (" 等" if len(authors) > 4 else "")
        venue = " · ".join(str(v) for v in (book.get("venue"), book.get("year")) if v)
        search = " ".join([heading, book.get("title_zh") or "", shown, venue]).lower()
        zh = f'<span class="zh">{escape(book["title_zh"])}</span>' if book.get("title_zh") and book.get("title") else ""
        cards.append(
            f'<a class="book" href="{escape(quote(book["href"]))}" data-key="{escape(book["key"])}" '
            f'data-title="{escape(heading)}" data-year="{escape(str(book.get("year") or ""))}" data-search="{escape(search)}">'
            f'<span class="venue">{escape(venue)}</span><span class="title">{escape(heading)}</span>{zh}'
            f'<span class="authors">{escape(shown)}</span>'
            f'<span class="meta"><span class="bar"><span></span></span><span class="stat"></span></span></a>'
        )
    body = "".join(cards) or '<p class="empty">这个文件夹里还没有阅读器网页。</p>'
    return (
        '<!doctype html><html lang="zh-Hans"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{escape(title)}</title><style>{STYLE}</style></head><body>'
        f'<header><span class="badge">PAPER READER</span><h1>{escape(title)}</h1><span class="count">{len(books)} 篇</span></header>'
        '<div class="tools"><input id="q" type="search" placeholder="按标题、作者、刊物筛选">'
        '<select id="sort"><option value="title">按标题</option><option value="year">按年份</option>'
        '<option value="progress">按阅读进度</option></select></div>'
        f'<main>{body}</main><script>{SCRIPT}</script></body></html>'
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True, help="folder that holds reader HTML files")
    parser.add_argument("--output", type=Path, help="defaults to <folder>/index.html")
    parser.add_argument("--title", default="我的论文书架")
    args = parser.parse_args()
    output = args.output or args.folder / "index.html"
    books = scan(args.folder, output)
    output.write_text(render(books, args.title), encoding="utf-8")
    print(f"{output} ({len(books)} readers)")


if __name__ == "__main__":
    main()
