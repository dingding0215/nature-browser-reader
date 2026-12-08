"""Build a bookshelf page (index.html) that lists every reader HTML in a folder."""

import argparse
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import quote

DATA = re.compile(r'<script type="application/json" id="reader-data">(.*?)</script>', re.S)

STYLE = """
:root { --canvas:#edefeb; --page:#fff; --ink:#1e2124; --ink2:#3a3f44; --muted:#5d6369; --faint:#8b9197; --line:#e2e4df; --line2:#cfd2cc;
  --accent:#2c4a7c; --soft:#e8edf5; --marker:#ffe58a; --marker-soft:#fff6cf; --marker-ink:#6b5200;
  --ui:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;
  --serif:Charter,"Iowan Old Style","Source Serif 4",Georgia,"Noto Serif CJK SC","Songti SC",serif; }
@media (prefers-color-scheme: dark) { :root { --canvas:#121417; --page:#1a1d21; --ink:#e3e6ea; --ink2:#c7ccd2; --muted:#a2a9b2; --faint:#79818b; --line:#2b3037; --line2:#3d444d; --accent:#93b4ec; --soft:#233149; --marker:#e6c34d; --marker-soft:#3b3420; --marker-ink:#f3dc8c; } }
* { box-sizing:border-box; } body { margin:0; background:var(--canvas); color:var(--ink); font:15px/1.6 var(--ui); -webkit-font-smoothing:antialiased; }
header { max-width:1160px; margin:auto; padding:48px clamp(16px,4vw,40px) 8px; display:flex; flex-wrap:wrap; align-items:flex-end; gap:16px 24px; }
.badge { display:inline-block; margin-bottom:10px; padding:3px 9px; border-radius:999px; background:var(--accent); color:#fff; font-size:.64rem; font-weight:800; letter-spacing:.05em; }
h1 { margin:0; font:600 2.1rem/1.15 var(--serif); letter-spacing:-.01em; } .count { color:var(--muted); font-size:.9rem; margin-top:6px; }
.tools { margin-left:auto; display:flex; gap:8px; flex-wrap:wrap; }
.tools input, .tools select { height:38px; padding:0 16px; border:1px solid var(--line2); border-radius:999px; background:var(--page); color:var(--ink); font:inherit; font-size:.86rem; }
.tools input { width:min(320px,80vw); }
main { display:grid; grid-template-columns:repeat(auto-fill,minmax(250px,1fr)); gap:20px; max-width:1160px; margin:auto; padding:24px clamp(16px,4vw,40px) 40px; }
.book { display:flex; flex-direction:column; min-height:320px; padding:24px 22px 18px; border-radius:6px 14px 14px 6px; background:var(--page); color:inherit; text-decoration:none;
  box-shadow:inset 6px 0 0 var(--accent), 0 1px 2px rgba(0,0,0,.05), 0 10px 28px rgba(0,0,0,.06); transition:transform .15s, box-shadow .15s; }
.book:hover { transform:translateY(-3px); box-shadow:inset 6px 0 0 var(--accent), 0 2px 4px rgba(0,0,0,.06), 0 18px 40px rgba(0,0,0,.1); }
.book:focus-visible { outline:2px solid var(--accent); outline-offset:3px; }
.venue { color:var(--accent); font-size:.74rem; font-weight:700; }
.title { margin-top:14px; font:600 1.22rem/1.28 var(--serif); letter-spacing:-.005em; } .zh { margin-top:8px; color:var(--muted); font-size:.88rem; line-height:1.55; }
.authors { margin-top:12px; color:var(--faint); font-size:.78rem; }
.meta { display:grid; gap:6px; margin-top:auto; padding-top:18px; font-size:.76rem; color:var(--muted); }
.book[hidden] { display:none; }
.book .bar { height:4px; border-radius:4px; background:var(--line); overflow:hidden; } .book .bar span { display:block; height:100%; background:var(--accent); }
.empty { color:var(--muted); grid-column:1/-1; text-align:center; padding:48px; border:1px dashed var(--line2); border-radius:16px; }
.favs { max-width:1160px; margin:auto; padding:8px clamp(16px,4vw,40px) 64px; }
.favs h2 { margin:16px 0 4px; font:600 1.5rem/1.2 var(--serif); } .favs > p { margin:0 0 8px; color:var(--muted); font-size:.86rem; }
.favs h3 { margin:24px 0 10px; font-size:.92rem; }
.favgrid { display:grid; grid-template-columns:repeat(auto-fill,minmax(320px,1fr)); gap:12px; }
.fav { display:block; padding:14px 16px; border-radius:14px; background:var(--page); color:inherit; text-decoration:none; box-shadow:0 1px 2px rgba(0,0,0,.05); }
.fav:hover { box-shadow:0 8px 24px rgba(0,0,0,.08); }
.fav small { color:var(--faint); font-size:.74rem; }
.fav p { margin:8px 0 0; padding:6px 10px; border-left:3px solid var(--marker); background:var(--marker-soft); border-radius:0 6px 6px 0; font:.84rem/1.6 var(--serif); color:var(--ink2); white-space:pre-wrap; max-height:6.4em; overflow:hidden; }
.fav .why { border:0; background:none; padding:0; font-family:var(--ui); color:var(--ink); }
@media (prefers-reduced-motion: reduce) { .book { transition:none; } .book:hover { transform:none; } }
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
  book.querySelector('.stat').textContent = progress ? `读了 ${Math.round(progress * 100)}%，${notes} 条笔记，${marks} 处划线` : '还没开始读';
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
const TAGS = {funnel:'引言从大说到小',context:'背景铺得好',problem:'问题引得自然',gap:'说清哪里不够',contribution:'贡献讲得清楚',motivation:'讲清为什么这么做',transition:'承上启下',results:'结果说得到位',limits:'坦白局限',figures:'讲图讲表',abstract:'标题和摘要',structure:'整篇的结构'};
const KINDS = {paper:'全文',section:'章节',block:'段落',passage:'摘录',analysis:'写法分析'};
const favs = (read('nature-browser-reader:favorites', []) || []).filter(f => f && typeof f.paperKey === 'string' && Array.isArray(f.tags));
const box = document.getElementById('favs');
if (favs.length) {
  const groups = new Map();
  for (const f of favs) { const t = f.tags[0] || ''; if (!groups.has(t)) groups.set(t, []); groups.get(t).push(f); }
  box.append(Object.assign(document.createElement('h2'), { textContent: '写作素材库' }), Object.assign(document.createElement('p'), { textContent: `从各篇论文里收藏的 ${favs.length} 处好写法，按写得好的方面分组。` }));
  for (const [tag, list] of groups) {
    box.append(Object.assign(document.createElement('h3'), { textContent: TAGS[tag] || tag || '没打标签' }));
    const grid = Object.assign(document.createElement('div'), { className: 'favgrid' });
    box.append(grid);
    for (const f of list) {
      const href = typeof f.href === 'string' && !f.href.includes(':') ? f.href + (f.blockId ? '#source-' + f.blockId : '') : '#';
      const a = Object.assign(document.createElement('a'), { className: 'fav', href });
      a.append(Object.assign(document.createElement('small'), { textContent: `${KINDS[f.kind] || ''}，来自《${f.paperTitle || ''}》${f.blockId ? ' ' + f.blockId : ''}` }));
      const text = f.textAlt || f.text || f.analysis || '';
      if (text) a.append(Object.assign(document.createElement('p'), { textContent: text }));
      if (f.note) a.append(Object.assign(document.createElement('p'), { className: 'why', textContent: '好在哪：' + f.note }));
      grid.append(a);
    }
  }
}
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
    assets = Path(__file__).resolve().parents[1] / "assets"
    styles = "".join((assets / name).read_text(encoding="utf-8") for name in ("charts.css", "figure_library.css"))
    gallery = (assets / "figure_library.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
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
            f'<span class="meta"><span class="stat"></span><span class="bar"><span></span></span></span></a>'
        )
    body = "".join(cards) or '<p class="empty">这个文件夹里还没有生成好的阅读器。先用 render_reader.py 生成一篇，再重新运行这个脚本。</p>'
    return (
        '<!doctype html><html lang="zh-Hans"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{escape(title)}</title><style>{STYLE}{styles}</style></head><body>'
        f'<header><div><span class="badge">PAPER READER</span><h1>{escape(title)}</h1><p class="count">{len(books)} 篇论文</p></div>'
        '<div class="tools"><button type="button" id="figure-library-open" class="fg-primary">图表收藏</button><input id="q" type="search" placeholder="找标题、作者或期刊">'
        '<select id="sort"><option value="title">按标题排</option><option value="year">最新的在前</option>'
        '<option value="progress">读得多的在前</option></select></div></header>'
        f'<main>{body}</main><section class="favs" id="favs"></section><script>{SCRIPT}</script><script>{gallery}</script></body></html>'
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
