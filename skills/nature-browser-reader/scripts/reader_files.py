"""Local document extraction and bounded, inline question attachments."""
import base64
import io
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

MAX_FILE = 16 * 1024 * 1024
MAX_TEXT = 60_000
MAX_IMAGES = 6
MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_FILES = 6
TEXT = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".tex", ".log", ".py", ".bib", ".ris"}


class FileError(ValueError):
    """An error code safe to display in the browser."""


def decode(value, limit):
    if not isinstance(value, str) or not value or len(value) > 4 * ((limit + 2) // 3):
        raise FileError("file_size")
    try:
        raw = base64.b64decode(value, validate=True)
    except ValueError as exc:
        raise FileError("bad_file") from exc
    if len(raw) > limit:
        raise FileError("file_size")
    return raw


def filename(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 220 or re.search(r"[/\\\x00-\x1f]", value):
        raise FileError("bad_file")
    return value


def pdf_module():
    try:
        import pymupdf
    except ImportError as exc:
        raise FileError("install_pdf") from exc
    return pymupdf


def page_numbers(spec, count):
    if not isinstance(spec, str) or len(spec) > 240:
        raise FileError("pages")
    if not spec.strip():
        return list(range(1, count + 1))
    pages = {}
    for part in spec.replace("，", ",").split(","):
        match = re.fullmatch(r"\s*(\d+)(?:\s*[-–]\s*(\d+))?\s*", part)
        if not match:
            raise FileError("pages")
        a, b = int(match[1]), int(match[2] or match[1])
        if not 1 <= a <= b <= count:
            raise FileError("pages")
        pages.update(dict.fromkeys(range(a, b + 1)))
    return list(pages)


def page_image(page, clip=None, edge=2000):
    pdf = pdf_module()
    rect = page.rect if clip is None else page.rect & pdf.Rect(clip)
    if rect.is_empty or rect.is_infinite:
        raise FileError("pages")
    scale = min(4, edge / max(rect.width, rect.height))
    return page.get_pixmap(matrix=pdf.Matrix(scale, scale), clip=rect, alpha=False, annots=False)


def document_text(ext, raw):
    if ext == ".docx":
        with ZipFile(io.BytesIO(raw)) as doc:
            info = doc.getinfo("word/document.xml")
            if info.file_size > 20 * 1024 * 1024:
                raise FileError("file_size")
            xml = doc.read(info)
        if b"<!DOCTYPE" in xml.upper():
            raise FileError("bad_file")
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        root = ET.fromstring(xml)
        def blocks(parent):
            for child in parent:
                if child.tag == word + "p":
                    text = "".join((e.text or "") if e.tag == word + "t" else "\t" if e.tag == word + "tab"
                                   else "\n" if e.tag == word + "br" else "" for e in child.iter())
                    if text.strip():
                        yield text.strip()
                elif child.tag == word + "tbl":
                    # Preserve row and column boundaries, including empty cells.
                    yield "\n".join("\t".join(" ".join(blocks(cell)) for cell in row.findall(word + "tc"))
                                    for row in child.findall(word + "tr"))
                else:
                    yield from blocks(child)
        return "\n\n".join(blocks(root)).strip()
    if ext not in TEXT:
        raise FileError("file_type")
    for codec in (["utf-16"] if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "gb18030"]):
        try:
            text = raw.decode(codec)
            if not re.search(r"[\x00-\x08\x0b\x0e-\x1f]", text):
                return text.replace("\r\n", "\n").strip()
        except UnicodeError:
            continue
    raise FileError("encoding")


def prepare(payload):
    """Return precisely what can be reviewed before sending. No attachment store."""
    if not isinstance(payload, dict):
        raise FileError("bad_file")
    name = filename(payload.get("name"))
    ext = Path(name).suffix.lower()
    raw = decode(payload.get("data"), MAX_FILE)
    result = {"name": name, "images": [], "emptyPages": []}
    try:
        if ext == ".pdf":
            with pdf_module().open(stream=raw, filetype="pdf") as doc:
                if doc.needs_pass:
                    raise FileError("locked")
                pages = page_numbers(payload.get("pages", ""), len(doc))
                result["pageCount"] = len(doc)
                images = payload.get("asImages") is True
                if len(pages) > (MAX_IMAGES if images else 200):
                    raise FileError("page_limit")
                parts, size = [], 0
                for n in pages:
                    page = doc[n - 1]
                    if images:
                        raw_image = page_image(page).tobytes("jpeg", jpg_quality=90)
                        size += len(raw_image)
                        if size > MAX_IMAGE_BYTES:
                            raise FileError("image_size")
                        result["images"].append({"type": "image/jpeg", "page": n,
                                                 "data": base64.b64encode(raw_image).decode()})
                    else:
                        text = page.get_text("text", sort=True).strip()
                        if text:
                            parts.append(f"[p. {n}]\n{text}")
                            size += len(parts[-1])
                            if size > MAX_TEXT:
                                break
                        else:
                            result["emptyPages"].append(n)
                text = "\n\n".join(parts)
        else:
            text = document_text(ext, raw)
    except FileError:
        raise
    except Exception as exc:
        raise FileError("bad_file") from exc
    if not text and not result["images"]:
        raise FileError("scan" if ext == ".pdf" else "empty")
    result.update(text=text[:MAX_TEXT], truncated=len(text) > MAX_TEXT)
    return result


def attachments(items):
    """Validate again at the model boundary. Never accept paths or remote image URLs."""
    if not isinstance(items, list) or len(items) > MAX_FILES:
        raise FileError("file_count")
    clean = []
    chars = count = size = 0
    for item in items:
        if not isinstance(item, dict):
            raise FileError("bad_file")
        name = filename(item.get("name"))
        text = item.get("text", "")
        images = item.get("images", [])
        if not isinstance(text, str) or not isinstance(images, list) or not (text.strip() or images):
            raise FileError("empty")
        chars += len(text)
        if chars > MAX_TEXT:
            raise FileError("text_size")
        text.encode("utf-8")
        checked = []
        for image in images:
            count += 1
            if count > MAX_IMAGES:
                raise FileError("image_size")
            if not isinstance(image, dict):
                raise FileError("bad_file")
            mime, page = image.get("type"), image.get("page")
            if mime not in ("image/png", "image/jpeg") or (page is not None and (type(page) is not int or page < 1)):
                raise FileError("bad_file")
            raw = decode(image.get("data"), MAX_IMAGE_BYTES)
            size += len(raw)
            if size > MAX_IMAGE_BYTES:
                raise FileError("image_size")
            if not raw.startswith(b"\x89PNG\r\n\x1a\n" if mime == "image/png" else b"\xff\xd8\xff"):
                raise FileError("bad_file")
            checked.append({"type": mime, "page": page, "data": image["data"]})
        clean.append({"name": name, "text": text, "images": checked})
    return clean


def model_input(question):
    """Keep image bytes out of the prompt. Match each image to a file and optional page."""
    data = dict(question)
    images = []
    if "attachments" in data:
        data["attachments"] = []
        for item in question["attachments"]:
            refs = []
            for image in item["images"]:
                images.append(image)
                refs.append({"image": len(images), "page": image.get("page")})
            data["attachments"].append({"name": item["name"], "text": item["text"], "images": refs})
    return json.dumps(data, ensure_ascii=False), images
