"""Prepare a source map for translation by any file-capable agent."""
import argparse
import json
from pathlib import Path
import re

from reader_files import document_text, page_image, page_numbers, pdf_module
from word_math import read_docx


def extract(source, folder, pages="", crops=()):
    if (folder / "source_map.json").exists():
        raise ValueError("Choose a new output folder to preserve the existing source map.")
    ext = source.suffix.lower()
    folder.mkdir(parents=True, exist_ok=True)
    paper = {"title": source.stem, "title_zh": "", "source_type": ext.lstrip(".")}
    blocks, previews, figures = [], [], []
    result_extra = {}

    def add(text, page=None, kind="paragraph", **extra):
        n = len(blocks) + 1
        blocks.append(dict(id=f"S{n:04d}", order=n, type=kind, page=page,
                           original_text=text.strip(), translation="", **extra))

    def save(pixmap, name):
        with (folder / name).open("xb") as stream:
            stream.write(pixmap.tobytes("png"))
        return name

    if ext == ".pdf":
        with pdf_module().open(source) as doc:
            if doc.needs_pass:
                raise ValueError("Unlock the PDF first.")
            paper["title"] = (doc.metadata or {}).get("title") or source.stem
            selected = page_numbers(pages, len(doc))
            if any(int(c[0]) not in selected or int(c[0]) != c[0] for c in crops):
                raise ValueError("Each figure must be on a selected page.")
            for n in selected:
                page = doc[n - 1]
                preview = save(page_image(page), f"page-{n}.png")
                previews.append(dict(page=n, preview=preview, width=page.rect.width, height=page.rect.height))
                start = len(blocks)
                for x0, y0, x1, y1, text, _, kind, *_ in page.get_text("blocks", sort=True):
                    if kind == 0 and text.strip():
                        add(text, n, bbox=[x0, y0, x1, y1])
                if len(blocks) == start:
                    add("", n, confidence="low", needs_transcription=True)
                for p, *rect in crops:
                    if p == n:
                        fid = f"F{len(figures)+1:03d}"
                        image = save(page_image(page, rect, 3000), fid + ".png")
                        figures.append(dict(id=fid, page=n, image_path=image, placed_after=blocks[-1]["id"]))
    elif ext == ".docx":
        if pages or crops:
            raise ValueError("--pages and --figure apply to PDF only.")
        word = read_docx(source.read_bytes())
        for name, data in word["images"].items():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(data)
        equations = []
        for item in word["blocks"]:
            kind = item["type"]
            if kind == "figure":
                fid = f"F{len(figures)+1:03d}"
                entry = dict(id=fid, image_path=item["image"])
                if blocks:
                    entry["placed_after"] = blocks[-1]["id"]
                figures.append(entry)
                continue
            extra = {"rows": item["rows"]} if kind == "table" else {}
            add(item["text"], kind=kind, **extra)
            if kind == "equation":
                eq = dict(id=blocks[-1]["id"], equation_number=item.get("number", ""))
                if item["text"].startswith("$") and item["text"].endswith("$") and "\u27e6" not in item["text"]:
                    eq["latex"] = item["text"].strip("$")
                equations.append(eq)
        math = word["math"]
        failed = [k for k, v in math.items() if not v.get("svg")]
        result_extra = dict(math=math, equations=equations)
        if failed:
            print("Formulas kept as images, check them in Word:", ", ".join(failed))
    else:
        if pages or crops:
            raise ValueError("--pages and --figure apply to PDF only.")
        text = document_text(ext, source.read_bytes())
        for part in re.split(r"\n\s*\n|(?=^#{1,6} )", text, flags=re.M):
            if part.strip():
                add(part, kind="heading" if re.match(r"^#{1,6} ", part) else "paragraph")
    if not blocks:
        raise ValueError("No readable content found.")
    result = dict(paper=paper, blocks=blocks, pages=previews, figures=figures, equations=[], glossary=[])
    result.update(result_extra)
    if ext == ".docx" and len(re.findall(r"[\u4e00-\u9fff]", "".join(b["original_text"] for b in blocks[:40]))) > 40:
        result["source_language"] = "zh"
    with (folder / "source_map.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="New folder for the source map and page images")
    parser.add_argument("--pages", default="", help="One-based PDF pages, e.g. 1,3-5")
    parser.add_argument("--figure", action="append", type=float, nargs=5, default=[],
                        metavar=("PAGE", "LEFT", "TOP", "RIGHT", "BOTTOM"), help="Crop a figure in PDF points")
    args = parser.parse_args()
    try:
        result = extract(args.source, args.out, args.pages, args.figure)
    except Exception as exc:
        parser.exit(1, f"Could not import paper: {exc}\n")
    scans = [str(b["page"]) for b in result["blocks"] if b.get("needs_transcription")]
    print(args.out / "source_map.json")
    print("Draft only. Verify reading order, figures and metadata, then translate and prepare guide.json.")
    if scans:
        print("Transcribe from page images:", ", ".join(scans))


if __name__ == "__main__":
    main()
