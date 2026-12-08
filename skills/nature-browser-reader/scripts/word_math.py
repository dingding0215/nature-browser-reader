"""Read Word formulas without Office.

* MathType / Equation Editor objects: the WMF preview Word stores beside each object is
  replayed record by record into an SVG that keeps every glyph at its original position.
  The old route (rasterise with System.Drawing into a fixed 2400x1600 box) stretched the
  glyphs vertically and made them overlap.
* Word native equations (OMML) become LaTeX, rendered by the bundled KaTeX.
* read_docx() returns paragraphs with formula tokens, tables with merged cells, and images.

Command line:
  python word_math.py preview paper.docx out_folder     # write one SVG per formula, for checking
"""
import argparse
from html import escape
import io
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
from zipfile import ZipFile

TOKEN = "\u27e6{}\u27e7"            # ⟦M0001⟧ marks an inline formula image in block text
TOKEN_RE = re.compile("\u27e6([A-Za-z][A-Za-z0-9_-]{0,63})\u27e7")
NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "v": "urn:schemas-microsoft-com:vml",
    "o": "urn:schemas-microsoft-com:office:office",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
}
W, M, R = ("{%s}" % NS[k] for k in ("w", "m", "r"))
MAX_PART = 30 * 1024 * 1024

# ---------------------------------------------------------------- legacy math fonts

SYMBOL = dict(zip(range(0x41, 0x5B), "ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖ"))
SYMBOL.update(zip(range(0x61, 0x7B), "αβχδεφγηιϕκλμνοπθρστυϖωξψζ"))
SYMBOL.update({
    0x22: "∀", 0x24: "∃", 0x27: "∋", 0x2A: "∗", 0x2D: "−", 0x40: "≅", 0x5C: "∴", 0x5E: "⊥", 0x60: "‾", 0x7E: "∼",
    0xA1: "ϒ", 0xA2: "′", 0xA3: "≤", 0xA4: "⁄", 0xA5: "∞", 0xA6: "ƒ", 0xA7: "♣", 0xA8: "♦", 0xA9: "♥", 0xAA: "♠",
    0xAB: "↔", 0xAC: "←", 0xAD: "↑", 0xAE: "→", 0xAF: "↓", 0xB0: "°", 0xB1: "±", 0xB2: "″", 0xB3: "≥", 0xB4: "×",
    0xB5: "∝", 0xB6: "∂", 0xB7: "•", 0xB8: "÷", 0xB9: "≠", 0xBA: "≡", 0xBB: "≈", 0xBC: "…", 0xBD: "⏐", 0xBE: "⎯",
    0xBF: "↵", 0xC0: "ℵ", 0xC1: "ℑ", 0xC2: "ℜ", 0xC3: "℘", 0xC4: "⊗", 0xC5: "⊕", 0xC6: "∅", 0xC7: "∩", 0xC8: "∪",
    0xC9: "⊃", 0xCA: "⊇", 0xCB: "⊄", 0xCC: "⊂", 0xCD: "⊆", 0xCE: "∈", 0xCF: "∉", 0xD0: "∠", 0xD1: "∇", 0xD2: "®",
    0xD3: "©", 0xD4: "™", 0xD5: "∏", 0xD6: "√", 0xD7: "⋅", 0xD8: "¬", 0xD9: "∧", 0xDA: "∨", 0xDB: "⇔", 0xDC: "⇐",
    0xDD: "⇑", 0xDE: "⇒", 0xDF: "⇓", 0xE0: "◊", 0xE1: "〈", 0xE2: "®", 0xE3: "©", 0xE4: "™", 0xE5: "∑", 0xE6: "⎛",
    0xE7: "⎜", 0xE8: "⎝", 0xE9: "⎡", 0xEA: "⎢", 0xEB: "⎣", 0xEC: "⎧", 0xED: "⎨", 0xEE: "⎩", 0xEF: "⎪", 0xF1: "〉",
    0xF2: "∫", 0xF3: "⌠", 0xF4: "⎮", 0xF5: "⌡", 0xF6: "⎞", 0xF7: "⎟", 0xF8: "⎠", 0xF9: "⎤", 0xFA: "⎥", 0xFB: "⎦",
    0xFC: "⎫", 0xFD: "⎬", 0xFE: "⎭",
})
# MT Extra ships with MathType and Office's Equation Editor. Only the glyphs with a sure Unicode
# match are remapped; the rest keep the original font so an installed MT Extra still draws them.
MT_EXTRA = {
    0x24: "ˆ", 0x25: "˜", 0x26: "˙", 0x27: "¨", 0x28: "⃛",            # MathType embellishments: hat, tilde, dots
    0x3D: "≪", 0x3F: "≫", 0x67: "·", 0x6C: "ℓ", 0x68: "ℏ",
    0x4C: "⋯", 0x4D: "⋮", 0x4E: "⋰", 0x4F: "⋱",
}
SCRIPT_CAPS = dict(zip(range(0x41, 0x5B), "𝒜ℬ𝒞𝒟ℰℱ𝒢ℋℐ𝒥𝒦ℒℳ𝒩𝒪𝒫𝒬ℛ𝒮𝒯𝒰𝒱𝒲𝒳𝒴𝒵"))
CHARSETS = {128: "cp932", 129: "cp949", 134: "gb18030", 136: "big5", 161: "cp1253", 162: "cp1254", 177: "cp1255",
            178: "cp1256", 186: "cp1257", 204: "cp1251", 222: "cp874", 238: "cp1250"}
MATH_FONTS = "'Times New Roman', Times, 'STIX Two Math', 'Cambria Math', 'Noto Serif', serif"


def decode_glyphs(raw, face, charset):
    """Map a WMF byte string to Unicode, one entry per glyph advance."""
    name = face.lower()
    if name == "symbol" or charset == 2 and "symbol" in name:
        return [SYMBOL.get(b, chr(b)) for b in raw], MATH_FONTS
    if name == "mt extra":
        return [MT_EXTRA.get(b, chr(b)) for b in raw], "'MT Extra', " + MATH_FONTS
    if name.startswith("euclid math one") or name == "mt script":
        return [SCRIPT_CAPS.get(b, chr(b)) for b in raw], MATH_FONTS
    codec = CHARSETS.get(charset)
    if codec:
        text = raw.decode(codec, "replace")
        family = f"'{face}', 'SimSun', 'Songti SC', 'Noto Serif CJK SC', serif"
        return list(text), family
    return list(raw.decode("cp1252", "replace")), f"'{face}', " + MATH_FONTS


# ---------------------------------------------------------------- WMF -> SVG

class WmfError(ValueError):
    pass


def _color(value):
    r, g, b = value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF
    return "currentColor" if (r, g, b) == (0, 0, 0) else f"#{r:02x}{g:02x}{b:02x}"


def wmf_to_svg(data, label=""):
    """Return a dict with svg markup, size in em and baseline offset, or raise WmfError.

    Text-and-line metafiles (what MathType and Equation Editor write) are supported.
    Bitmaps inside the metafile are not; those raise WmfError so the caller can fall back.
    """
    if len(data) < 40:
        raise WmfError("metafile too short")
    off, units = 0, None
    if data[:4] == b"\xd7\xcd\xc6\x9a":
        left, top, right, bottom, units = struct.unpack("<hhhhH", data[6:16])
        off = 22
    header_words = struct.unpack("<H", data[off + 2:off + 4])[0]
    off += header_words * 2
    org, ext = [0, 0], None
    cp = [0, 0]
    align = 0
    objects = []
    font = {"h": 12, "italic": 0, "weight": 400, "face": "Times New Roman", "charset": 0}
    pen = {"w": 1, "color": "currentColor", "none": False}
    brush = {"color": "currentColor", "none": False}
    text_color = "currentColor"
    poly_mode = "evenodd"
    parts, glyph_runs = [], []
    lines = []

    def new_object(obj):
        for i, slot in enumerate(objects):
            if slot is None:
                objects[i] = obj
                return
        objects.append(obj)

    def pen_attr():
        if pen["none"]:
            return 'stroke="none"'
        return f'stroke="{pen["color"]}" stroke-width="{max(pen["w"], 1)}" stroke-linecap="square"'

    def points(body, count, start=0):
        values = struct.unpack(f"<{2 * count}h", body[start:start + 4 * count])
        return " ".join(f"{values[i]},{values[i + 1]}" for i in range(0, len(values), 2))

    while off + 6 <= len(data):
        size, fn = struct.unpack("<IH", data[off:off + 6])
        if size < 3 or off + size * 2 > len(data):
            raise WmfError("broken record")
        body = data[off + 6:off + size * 2]
        off += size * 2
        if fn == 0x0000:
            break
        if fn == 0x020B:                                   # SETWINDOWORG (y, x)
            org = list(struct.unpack("<hh", body[:4])[::-1])
        elif fn == 0x020C:                                 # SETWINDOWEXT (y, x)
            ext = list(struct.unpack("<hh", body[:4])[::-1])
        elif fn == 0x012E:                                 # SETTEXTALIGN
            align = struct.unpack("<H", body[:2])[0]
        elif fn == 0x0209:                                 # SETTEXTCOLOR
            text_color = _color(struct.unpack("<I", body[:4])[0])
        elif fn == 0x0106:
            poly_mode = "evenodd" if struct.unpack("<H", body[:2])[0] == 1 else "nonzero"
        elif fn == 0x02FB:                                 # CREATEFONTINDIRECT
            h, _w, _esc, _ori, weight = struct.unpack("<hhhhh", body[:10])
            italic, charset = body[10], body[13]
            face_raw = body[18:50].split(b"\0")[0]
            face = face_raw.decode(CHARSETS.get(charset, "cp1252"), "replace") or "Times New Roman"
            size_em = abs(h) if h < 0 else round(h * 0.86)  # positive height is the cell, not the em
            new_object(("font", {"h": size_em or 12, "italic": italic, "weight": weight or 400,
                                 "face": face, "charset": charset}))
        elif fn == 0x02FA:                                 # CREATEPENINDIRECT
            style, width = struct.unpack("<HH", body[:4])
            color = struct.unpack("<I", body[6:10])[0]
            new_object(("pen", {"w": width, "color": _color(color), "none": (style & 0x0F) == 5}))
        elif fn == 0x02FC:                                 # CREATEBRUSHINDIRECT
            style = struct.unpack("<H", body[:2])[0]
            color = struct.unpack("<I", body[2:6])[0]
            new_object(("brush", {"color": _color(color), "none": style == 1}))
        elif fn in (0x00F7, 0x0142, 0x06FF, 0x01F9):       # palette, DIB brush, region: occupy a slot
            new_object(("other", {}))
        elif fn == 0x012D:                                 # SELECTOBJECT
            index = struct.unpack("<H", body[:2])[0]
            if index < len(objects) and objects[index]:
                kind, value = objects[index]
                if kind == "font":
                    font = value
                elif kind == "pen":
                    pen = value
                elif kind == "brush":
                    brush = value
        elif fn == 0x01F0:                                 # DELETEOBJECT
            index = struct.unpack("<H", body[:2])[0]
            if index < len(objects):
                objects[index] = None
        elif fn == 0x0214:                                 # MOVETO (y, x)
            cp = list(struct.unpack("<hh", body[:4])[::-1])
        elif fn == 0x0213:                                 # LINETO (y, x)
            end = list(struct.unpack("<hh", body[:4])[::-1])
            lines.append(f'<line x1="{cp[0]}" y1="{cp[1]}" x2="{end[0]}" y2="{end[1]}" {pen_attr()}/>')
            cp = end
        elif fn in (0x0324, 0x0325):                       # POLYGON / POLYLINE
            count = struct.unpack("<h", body[:2])[0]
            pts = points(body, count, 2)
            if fn == 0x0325:
                parts.append(f'<polyline points="{pts}" fill="none" {pen_attr()}/>')
            else:
                fill = "none" if brush["none"] else brush["color"]
                parts.append(f'<polygon points="{pts}" fill="{fill}" fill-rule="{poly_mode}" {pen_attr()}/>')
        elif fn == 0x0538:                                 # POLYPOLYGON
            n = struct.unpack("<H", body[:2])[0]
            counts = struct.unpack(f"<{n}H", body[2:2 + 2 * n])
            start, d = 2 + 2 * n, []
            for c in counts:
                vals = struct.unpack(f"<{2 * c}h", body[start:start + 4 * c])
                start += 4 * c
                d.append("M" + " L".join(f"{vals[i]},{vals[i + 1]}" for i in range(0, len(vals), 2)) + "Z")
            fill = "none" if brush["none"] else brush["color"]
            parts.append(f'<path d="{" ".join(d)}" fill="{fill}" fill-rule="{poly_mode}" {pen_attr()}/>')
        elif fn == 0x041B:                                 # RECTANGLE (bottom, right, top, left)
            b, r, t, l = struct.unpack("<hhhh", body[:8])
            fill = "none" if brush["none"] else brush["color"]
            parts.append(f'<rect x="{min(l, r)}" y="{min(t, b)}" width="{abs(r - l)}" height="{abs(b - t)}" fill="{fill}" {pen_attr()}/>')
        elif fn in (0x0521, 0x0A32):                       # TEXTOUT / EXTTEXTOUT
            if fn == 0x0521:
                count = struct.unpack("<h", body[:2])[0]
                raw = body[2:2 + count]
                p = 2 + count + (count & 1)
                y, x = struct.unpack("<hh", body[p:p + 4])
                dx = None
            else:
                y, x, count, options = struct.unpack("<hhhH", body[:8])
                p = 8 + (8 if options & 0x0006 else 0)
                raw = body[p:p + count]
                p += count + (count & 1)
                dx = list(struct.unpack(f"<{count}h", body[p:p + 2 * count])) if len(body) >= p + 2 * count else None
            glyphs, family = decode_glyphs(raw, font["face"], font["charset"])
            if dx and len(glyphs) != len(dx):          # multibyte text: one advance per byte
                merged, k = [], 0
                for g in glyphs:
                    width = len(g.encode(CHARSETS.get(font["charset"], "cp1252"), "replace"))
                    merged.append(sum(dx[k:k + width]))
                    k += width
                dx = merged
            if dx is None:
                dx = [round(font["h"] * 0.5)] * len(glyphs)
            total = sum(dx)
            start = cp[0] if align & 1 else x
            base = cp[1] if align & 1 else y
            horizontal = align & 0x06
            if horizontal == 6:
                start -= total // 2
            elif horizontal == 2:
                start -= total
            vertical = align & 0x18
            if vertical == 0:                          # TA_TOP: shift down by the ascent
                base += round(font["h"] * 0.89)
            elif vertical == 8:                        # TA_BOTTOM
                base -= round(font["h"] * 0.22)
            xs, pos = [], start
            for advance in dx:
                xs.append(pos)
                pos += advance
            if align & 1:
                cp[0] = start + total if horizontal not in (2, 6) else cp[0]
            keep = [(g, xx) for g, xx in zip(glyphs, xs) if g.strip()]
            if keep:
                style = (' font-style="italic"' if font["italic"] else "") + (' font-weight="bold"' if font["weight"] >= 600 else "")
                text = "".join(escape(g) for g, _ in keep)
                xlist = " ".join(str(xx) for _, xx in keep)
                fill = "currentColor" if text_color == "currentColor" else text_color
                parts.append(f'<text x="{xlist}" y="{base}" font-size="{font["h"]}" font-family="{escape(family)}"{style} fill="{fill}">{text}</text>')
                glyph_runs.append((font["h"], base, [(xx, g) for g, xx in keep], font["face"]))
        elif fn in (0x0626, 0x0102, 0x0201, 0x0103, 0x001E, 0x0127, 0x0107, 0x0104, 0x0105, 0x0231, 0x0211, 0x020D,
                    0x0410, 0x0412, 0x0416, 0x0418, 0x0419, 0x0420, 0x0228):
            continue                                       # escapes, modes and clip settings do not change the drawing
        elif fn in (0x0B41, 0x0F43, 0x0940, 0x0922, 0x0D33):
            raise WmfError("bitmap inside metafile")
        # Unknown records are ignored; MathType does not write them.
    if ext is None:
        raise WmfError("no window extent")
    if not glyph_runs and not parts and not lines:
        raise WmfError("empty drawing")
    width, height = abs(ext[0]), abs(ext[1])
    vx = org[0] if ext[0] > 0 else org[0] + ext[0]
    vy = org[1] if ext[1] > 0 else org[1] + ext[1]
    # The em is the size most glyphs are set in; using it makes the formula scale with the reader's text.
    # The em is the main text size: the largest size used by an ordinary text face. Symbol and
    # MT Extra also draw big operators and stretched brackets, so they only count as a fallback.
    def letter_face(face, glyphs):
        name = face.lower()
        if name in ("mt extra", "system"):
            return False
        if name == "symbol" or name.startswith("euclid"):
            return any(g.isalpha() for _x, g in glyphs)      # Greek or script letters, not operators
        return True
    letters = {}
    for h, _b, g, face in glyph_runs:
        if letter_face(face, g):
            letters[h] = letters.get(h, 0) + sum(1 for _x, ch in g if ch.isalnum())
    top = max(letters.values(), default=0)
    text_sizes = [h for h, n in letters.items() if top and n >= 0.3 * top]
    other_sizes = [h for h, _b, _g, face in glyph_runs if face.lower() != "system"]
    if text_sizes:
        em = max(text_sizes)
    elif other_sizes:
        em = min(other_sizes, key=lambda h: abs(h - 384)) if 384 in other_sizes else sorted(other_sizes)[len(other_sizes) // 2]
    else:
        em = height / 1.25
    baselines = {}
    for h, base, glyphs, face in glyph_runs:
        if h == em:
            baselines[base] = baselines.get(base, 0) + len(glyphs)
    baseline = max(baselines, key=baselines.get) if baselines else vy + height * 0.75
    alt = label or linear_text(glyph_runs, em, baseline)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vx} {vy} {width} {height}" '
           f'width="{width / em:.3f}em" height="{height / em:.3f}em" role="img" aria-label="{escape(alt)}">'
           f'<title>{escape(alt)}</title>{"".join(lines)}{"".join(parts)}</svg>')
    return {"svg": svg, "width_em": round(width / em, 3), "height_em": round(height / em, 3),
            "baseline_em": round((vy + height - baseline) / em, 3), "alt": alt, "units_per_inch": units}


def linear_text(glyph_runs, em, baseline):
    """A readable one-line version for search, copying and AI prompts: x_{i}^{2} style."""
    items = []
    for h, base, glyphs, face in glyph_runs:
        if face.lower() == "system":
            continue
        mark = ""
        if h < em * 0.85:
            mark = "^" if base < baseline - em * 0.12 else "_"
        elif base < baseline - em * 0.5:
            mark = "^"
        elif base > baseline + em * 0.5:
            mark = "_"
        items.extend((x, mark, g) for x, g in glyphs)
    items.sort()
    out, current, buffer = [], "", []
    def flush():
        if buffer:
            text = "".join(buffer)
            out.append(f"{current}{{{text}}}" if current else text)
            buffer.clear()
    for _x, mark, g in items:
        if mark != current:
            flush()
            current = mark
        buffer.append(g)
    flush()
    text = "".join(out)
    text = re.sub(r"\s*([=+−<>≤≥≈×·,])\s*", lambda m: f" {m[1]} " if m[1] != "," else ", ", text)
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- SVG sanitising for the renderer

SVG_TAGS = {"svg", "title", "g", "line", "polyline", "polygon", "path", "rect", "text", "tspan"}
SVG_ATTRS = {"viewBox", "width", "height", "role", "aria-label", "x", "y", "x1", "y1", "x2", "y2", "points", "d",
             "fill", "fill-rule", "stroke", "stroke-width", "stroke-linecap", "font-size", "font-family",
             "font-style", "font-weight", "transform", "xmlns"}


def clean_svg(markup, limit=400_000):
    """Allow only the drawing elements this module writes. Returns '' when anything else appears."""
    if len(markup) > limit or "<!" in markup:
        return ""
    try:
        root = ET.fromstring(markup)
    except ET.ParseError:
        return ""
    for element in root.iter():
        tag = element.tag.split("}")[-1]
        if tag not in SVG_TAGS:
            return ""
        for name, value in element.attrib.items():
            if name.split("}")[-1] not in SVG_ATTRS or re.search(r"url\(|javascript:|expression", value, re.I):
                return ""
    return markup


# ---------------------------------------------------------------- OMML -> LaTeX

ACCENTS = {"̂": r"\hat", "̃": r"\tilde", "̄": r"\bar", "̅": r"\overline", "̇": r"\dot", "̈": r"\ddot", "⃗": r"\vec",
           "́": r"\acute", "̀": r"\grave", "̆": r"\breve", "̌": r"\check", "˙": r"\dot", "^": r"\hat", "~": r"\tilde",
           "¯": r"\bar", "→": r"\vec", "⃑": r"\vec", "ˇ": r"\check"}
NARY = {"∑": r"\sum", "∏": r"\prod", "∐": r"\coprod", "∫": r"\int", "∬": r"\iint", "∭": r"\iiint", "∮": r"\oint",
        "⋃": r"\bigcup", "⋂": r"\bigcap", "⋁": r"\bigvee", "⋀": r"\bigwedge"}
SYMBOLS = {
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta", "ε": r"\varepsilon", "ϵ": r"\epsilon", "ζ": r"\zeta",
    "η": r"\eta", "θ": r"\theta", "ϑ": r"\vartheta", "ι": r"\iota", "κ": r"\kappa", "λ": r"\lambda", "μ": r"\mu",
    "ν": r"\nu", "ξ": r"\xi", "π": r"\pi", "ϖ": r"\varpi", "ρ": r"\rho", "ϱ": r"\varrho", "σ": r"\sigma", "ς": r"\varsigma",
    "τ": r"\tau", "υ": r"\upsilon", "φ": r"\varphi", "ϕ": r"\phi", "χ": r"\chi", "ψ": r"\psi", "ω": r"\omega",
    "Γ": r"\Gamma", "Δ": r"\Delta", "Θ": r"\Theta", "Λ": r"\Lambda", "Ξ": r"\Xi", "Π": r"\Pi", "Σ": r"\Sigma",
    "Υ": r"\Upsilon", "Φ": r"\Phi", "Ψ": r"\Psi", "Ω": r"\Omega", "∞": r"\infty", "±": r"\pm", "∓": r"\mp",
    "×": r"\times", "÷": r"\div", "·": r"\cdot", "⋅": r"\cdot", "≤": r"\le", "≥": r"\ge", "≠": r"\ne", "≈": r"\approx",
    "≡": r"\equiv", "∼": r"\sim", "≅": r"\cong", "∝": r"\propto", "∂": r"\partial", "∇": r"\nabla", "∈": r"\in",
    "∉": r"\notin", "⊂": r"\subset", "⊆": r"\subseteq", "∪": r"\cup", "∩": r"\cap", "→": r"\to", "←": r"\leftarrow",
    "⇒": r"\Rightarrow", "⇔": r"\Leftrightarrow", "↔": r"\leftrightarrow", "∀": r"\forall", "∃": r"\exists",
    "…": r"\ldots", "⋯": r"\cdots", "′": "'", "″": "''", "°": r"^{\circ}", "−": "-", "∗": "*", "ℓ": r"\ell",
    "ℏ": r"\hbar", "∅": r"\emptyset", "√": r"\surd", "⊥": r"\perp", "∥": r"\parallel", "⟨": r"\langle", "⟩": r"\rangle",
    "〈": r"\langle", "〉": r"\rangle", "‖": r"\|", "%": r"\%", "#": r"\#", "&": r"\&", "_": r"\_", "$": r"\$",
    "{": r"\{", "}": r"\}", "\\": r"\backslash",
}
FUNCTIONS = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "log",
             "ln", "lg", "exp", "lim", "max", "min", "sup", "inf", "det", "arg", "deg", "dim", "ker", "Pr", "gcd"}


def _val(element, path):
    found = element.find(path, NS)
    return found.get(M + "val") if found is not None else None


def _text(value, plain=False):
    out = []
    for ch in value:
        if ch in SYMBOLS:
            sym = SYMBOLS[ch]
            out.append(sym + (" " if sym[0] == "\\" and sym[-1].isalpha() else ""))
        elif ord(ch) > 0x7F and not plain:
            out.append(rf"\text{{{ch}}}")
        else:
            out.append(ch)
    return "".join(out)


def omml_to_latex(element):
    """Convert one m:oMath (or a child of it) into LaTeX."""
    def kids(e):
        return "".join(conv(c) for c in e)

    def arg(e, name):
        found = e.find(name, NS)
        return kids(found).strip() if found is not None else ""

    def group(value):
        return "{" + value + "}"

    def conv(e):
        tag = e.tag
        if tag in (M + "oMath", M + "e", M + "num", M + "den", M + "sub", M + "sup", M + "deg", M + "lim", M + "fName",
                   M + "oMathPara"):
            return kids(e)
        if tag.endswith("Pr") or tag in (W + "rPr", M + "argPr"):
            return ""
        if tag == M + "r":
            text = "".join(t.text or "" for t in e.iter(M + "t"))
            normal = _val(e, "m:rPr/m:sty") in ("p",) or e.find("m:rPr/m:nor", NS) is not None
            if normal and re.fullmatch(r"[A-Za-z]{2,}", text):
                return (rf"\{text} " if text in FUNCTIONS else rf"\mathrm{{{text}}}")
            if re.fullmatch(r"[A-Za-z]{2,}", text) and text in FUNCTIONS:
                return rf"\{text} "
            if normal and re.fullmatch(r"[A-Za-z]", text):
                return rf"\mathrm{{{text}}}"
            if re.search(r"[\u4e00-\u9fff]", text):
                return rf"\text{{{text}}}"
            return _text(text)
        if tag == M + "f":
            kind = _val(e, "m:fPr/m:type")
            num, den = arg(e, "m:num"), arg(e, "m:den")
            if kind == "lin":
                return f"{group(num)}/{group(den)}"
            if kind == "noBar":
                return rf"\genfrac{{}}{{}}{{0pt}}{{}}{group(num)}{group(den)}"
            return rf"\frac{group(num)}{group(den)}"
        if tag == M + "sSub":
            return f"{group(arg(e, 'm:e'))}_{group(arg(e, 'm:sub'))}"
        if tag == M + "sSup":
            return f"{group(arg(e, 'm:e'))}^{group(arg(e, 'm:sup'))}"
        if tag == M + "sSubSup":
            return f"{group(arg(e, 'm:e'))}_{group(arg(e, 'm:sub'))}^{group(arg(e, 'm:sup'))}"
        if tag == M + "sPre":
            return f"{{}}_{group(arg(e, 'm:sub'))}^{group(arg(e, 'm:sup'))}{group(arg(e, 'm:e'))}"
        if tag == M + "rad":
            deg = arg(e, "m:deg")
            hidden = _val(e, "m:radPr/m:degHide") in ("1", "on", "true")
            return (rf"\sqrt{group(arg(e, 'm:e'))}" if hidden or not deg else rf"\sqrt[{deg}]{group(arg(e, 'm:e'))}")
        if tag == M + "acc":
            ch = _val(e, "m:accPr/m:chr") or "̂"
            command = ACCENTS.get(ch, r"\hat")
            body = arg(e, "m:e")
            if command == r"\bar" and len(re.sub(r"\\[a-zA-Z]+|[{} ]", "x", body)) > 1:
                command = r"\overline"
            return command + group(body)
        if tag == M + "bar":
            pos = _val(e, "m:barPr/m:pos") or "top"
            return (r"\overline" if pos == "top" else r"\underline") + group(arg(e, "m:e"))
        if tag == M + "d":
            beg = _val(e, "m:dPr/m:begChr")
            end = _val(e, "m:dPr/m:endChr")
            sep = _val(e, "m:dPr/m:sepChr") or "|"
            beg = "(" if beg is None else beg
            end = ")" if end is None else end
            inner = (" " + _text(sep) + " ").join(kids(x).strip() for x in e.findall("m:e", NS))

            def fence(ch):
                if not ch:
                    return "."
                return {"{": r"\{", "}": r"\}", "⟨": r"\langle", "⟩": r"\rangle", "〈": r"\langle", "〉": r"\rangle",
                        "‖": r"\|", "⌊": r"\lfloor", "⌋": r"\rfloor", "⌈": r"\lceil", "⌉": r"\rceil"}.get(ch, ch)
            return rf"\left{fence(beg)} {inner} \right{fence(end)}"
        if tag == M + "nary":
            ch = _val(e, "m:naryPr/m:chr") or "∫"
            op = NARY.get(ch, _text(ch))
            limits = r"\limits" if _val(e, "m:naryPr/m:limLoc") == "undOvr" and op in (r"\int", r"\oint") else ""
            sub, sup = arg(e, "m:sub"), arg(e, "m:sup")
            out = op + limits
            if sub and _val(e, "m:naryPr/m:subHide") not in ("1", "on"):
                out += "_" + group(sub)
            if sup and _val(e, "m:naryPr/m:supHide") not in ("1", "on"):
                out += "^" + group(sup)
            return out + " " + arg(e, "m:e")
        if tag == M + "func":
            name = arg(e, "m:fName").strip()
            plain = re.sub(r"\\mathrm\{(\w+)\}", r"\1", name).strip()
            if plain in FUNCTIONS:
                name = "\\" + plain
            elif re.fullmatch(r"[A-Za-z]+", plain):
                name = rf"\operatorname{{{plain}}}"
            return name + " " + arg(e, "m:e")
        if tag == M + "limLow":
            base = arg(e, "m:e")
            base = r"\lim" if base.strip() in (r"\lim", r"\mathrm{lim}", "lim") else base
            return f"{group(base)}_{group(arg(e, 'm:lim'))}" if not base.startswith("\\lim") else f"{base}_{group(arg(e, 'm:lim'))}"
        if tag == M + "limUpp":
            return rf"\overset{group(arg(e, 'm:lim'))}{group(arg(e, 'm:e'))}"
        if tag == M + "groupChr":
            ch = _val(e, "m:groupChrPr/m:chr") or "⏟"
            pos = _val(e, "m:groupChrPr/m:pos") or "bot"
            if ch in "⏟⏞":
                return (r"\underbrace" if ch == "⏟" else r"\overbrace") + group(arg(e, "m:e"))
            return (r"\underset" if pos == "bot" else r"\overset") + group(_text(ch)) + group(arg(e, "m:e"))
        if tag == M + "m":
            rows = []
            for row in e.findall("m:mr", NS):
                rows.append(" & ".join(kids(c).strip() for c in row.findall("m:e", NS)))
            return r"\begin{matrix}" + r" \\ ".join(rows) + r"\end{matrix}"
        if tag == M + "eqArr":
            rows = [kids(x).strip() for x in e.findall("m:e", NS)]
            return r"\begin{aligned}" + r" \\ ".join(rows) + r"\end{aligned}"
        if tag in (M + "box", M + "borderBox", M + "phant"):
            inner = arg(e, "m:e")
            return rf"\boxed{{{inner}}}" if tag == M + "borderBox" else inner
        if tag == W + "r":
            return _text("".join(t.text or "" for t in e.iter(W + "t")))
        return kids(e)

    latex = conv(element)
    latex = re.sub(r"[ ]{2,}", " ", latex).strip()
    return latex


# ---------------------------------------------------------------- DOCX reader

def _read(zipfile, name, limit=MAX_PART):
    info = zipfile.getinfo(name)
    if info.file_size > limit:
        raise ValueError(f"{name} is too large")
    raw = zipfile.read(info)
    if b"<!DOCTYPE" in raw[:2048].upper():
        raise ValueError(f"{name} has a DOCTYPE")
    return raw


def read_docx(raw, math_prefix="M"):
    """Return {"blocks": [...], "math": {id: info}, "images": {name: bytes}} from DOCX bytes.

    Paragraph text keeps inline OMML as $...$ and MathType objects as ⟦M0001⟧ tokens.
    A paragraph holding only formulas becomes an equation block. Tables keep rows,
    gridSpan and vMerge so the reader can draw merged cells.
    """
    with ZipFile(io.BytesIO(raw)) as doc:
        root = ET.fromstring(_read(doc, "word/document.xml"))
        rels = {}
        if "word/_rels/document.xml.rels" in doc.namelist():
            for rel in ET.fromstring(_read(doc, "word/_rels/document.xml.rels")):
                rels[rel.get("Id")] = rel.get("Target", "")

        def part(target):
            name = target.lstrip("/") if target.startswith("/") else "word/" + target
            name = re.sub(r"[^/]+/\.\./", "", name)
            return _read(doc, name) if name in doc.namelist() else None

        math, images, counter = {}, {}, [0]

        def add_object(obj):
            data = obj.find(".//v:imagedata", NS)
            target = rels.get(data.get(R + "id")) if data is not None else None
            preview = part(target) if target else None
            counter[0] += 1
            key = f"{math_prefix}{counter[0]:04d}"
            style = (obj.find(".//v:shape", NS).get("style") if obj.find(".//v:shape", NS) is not None else "") or ""
            sizes = dict(re.findall(r"(width|height):([\d.]+)pt", style))
            entry = {"source": target or "", "width_pt": float(sizes.get("width", 0) or 0),
                     "height_pt": float(sizes.get("height", 0) or 0)}
            ole = obj.find("o:OLEObject", NS)
            if ole is not None:
                entry["prog_id"] = ole.get("ProgID", "")
            try:
                if not preview or not (target or "").lower().endswith(".wmf"):
                    raise WmfError("preview is not a WMF")
                entry.update(wmf_to_svg(preview))
            except (WmfError, struct.error) as exc:
                entry["error"] = str(exc)
                if preview:
                    images[f"math/{key}{Path(target).suffix.lower()}"] = preview
                    entry["image_path"] = f"math/{key}{Path(target).suffix.lower()}"
            math[key] = entry
            return TOKEN.format(key)

        def run_text(node, in_math=False):
            out = []
            for e in node:
                tag = e.tag
                if tag == M + "oMath":
                    out.append("$" + omml_to_latex(e) + "$")
                elif tag == M + "oMathPara":
                    out.append(" ".join("$" + omml_to_latex(x) + "$" for x in e.findall("m:oMath", NS)))
                elif tag == W + "object" or (tag == W + "pict" and e.find(".//v:imagedata", NS) is not None
                                             and e.find(".//o:OLEObject", NS) is not None):
                    out.append(add_object(e))
                elif tag == W + "t":
                    text = e.text or ""
                    out.append(text.replace("$", r"\$") if False else text)
                elif tag == W + "tab":
                    out.append("\t")
                elif tag in (W + "br", W + "cr"):
                    out.append("\n")
                elif tag in (W + "rPr", W + "pPr", W + "instrText", W + "del", W + "delText", W + "fldSimple" + "Pr"):
                    continue
                elif tag == W + "drawing":
                    blip = e.find(".//a:blip", NS)
                    target = rels.get(blip.get(R + "embed")) if blip is not None else None
                    data = part(target) if target else None
                    if data:
                        name = "media/" + Path(target).name
                        images[name] = data
                        out.append("\u27e6img:" + name + "\u27e7")
                else:
                    text = run_text(e)
                    if tag == W + "r":
                        align = _val_w(e, "w:rPr/w:vertAlign")
                        if align == "superscript" and text.strip():
                            text = sup_text(text)
                        elif align == "subscript" and text.strip():
                            text = sub_text(text)
                    out.append(text)
            return "".join(out)

        def paragraph_kind(p):
            style = _val_w(p, "w:pPr/w:pStyle") or ""
            if re.match(r"(?i)(heading|标题|title)\s*\d*", style) or _val_w(p, "w:pPr/w:outlineLvl") is not None:
                return "heading"
            if re.match(r"(?i)caption|题注", style):
                return "caption"
            return "paragraph"

        blocks = []

        def old_text(p):
            return "".join((e.text or "") if e.tag == W + "t" else "\t" if e.tag == W + "tab"
                           else "\n" if e.tag == W + "br" else "" for e in p.iter()).strip()

        def emit_paragraph(p):
            plain = old_text(p)
            text = run_text(p).strip()
            if not text:
                return
            pictures = re.findall("\u27e6img:([^\u27e7]+)\u27e7", text)
            text = re.sub("\u27e6img:[^\u27e7]+\u27e7", "", text).strip()
            for name in pictures:
                blocks.append({"type": "figure", "image": name})
            if not text:
                return
            only_math = not re.sub(r"\$[^$]+\$|\u27e6[^\u27e7]+\u27e7|[\s,.;:，。；：()（）\d#]+", "", text)
            if only_math and (TOKEN_RE.search(text) or "$" in text) and not re.search(r"[A-Za-z\u4e00-\u9fff]{3,}", re.sub(r"\$[^$]+\$", "", text)):
                number = re.search(r"[（(]\s*(\d+(?:[.\-]\d+)?[a-z]?)\s*[)）]\s*$", text)
                body = re.sub(r"[（(]\s*\d+(?:[.\-]\d+)?[a-z]?\s*[)）]\s*$", "", text).strip()
                blocks.append({"type": "equation", "text": body, "number": number[1] if number else "", "plain": plain})
            else:
                blocks.append({"type": paragraph_kind(p), "text": text, "plain": plain})

        def emit_table(tbl):
            rows, open_cells = [], {}
            for tr in tbl.findall("w:tr", NS):
                row, col = [], 0
                for tc in tr.findall("w:tc", NS):
                    span = int(_val_w(tc, "w:tcPr/w:gridSpan") or 1)
                    merge = tc.find("w:tcPr/w:vMerge", NS)
                    continuing = merge is not None and merge.get(W + "val") in (None, "continue")
                    if continuing and col in open_cells:
                        open_cells[col]["rowspan"] = open_cells[col].get("rowspan", 1) + 1
                    else:
                        text = "\n".join(t for t in (run_text(p).strip() for p in tc.findall(".//w:p", NS)) if t)
                        cell = {"text": text}
                        if span > 1:
                            cell["colspan"] = span
                        row.append(cell)
                        if merge is not None:
                            open_cells[col] = cell
                        else:
                            open_cells.pop(col, None)
                    col += span
                rows.append(row)
            if rows:
                plain = "\n".join("\t".join(" ".join(t for t in (old_text(p) for p in tc.findall(".//w:p", NS)) if t)
                                              for tc in tr.findall("w:tc", NS)) for tr in tbl.findall("w:tr", NS))
                blocks.append({"type": "table", "rows": rows, "plain": plain,
                               "text": "\n".join("\t".join(c["text"] for c in r) for r in rows)})

        def walk(parent):
            for child in parent:
                if child.tag == W + "p":
                    emit_paragraph(child)
                elif child.tag == W + "tbl":
                    emit_table(child)
                elif child.tag in (W + "sdt", W + "sdtContent", W + "body", W + "customXml"):
                    walk(child)

        walk(root.find("w:body", NS))
    # Authors sometimes resize a formula object in Word. Compare its displayed width with the
    # document's usual points-per-em and keep that ratio, so the reader shows the same proportion.
    ratios = sorted(e["width_pt"] / e["width_em"] for e in math.values() if e.get("svg") and e.get("width_pt") and e.get("width_em"))
    if ratios:
        usual = ratios[len(ratios) // 2]
        for e in math.values():
            if e.get("svg") and e.get("width_pt") and e.get("width_em"):
                scale = e["width_pt"] / e["width_em"] / usual
                if abs(scale - 1) > 0.06:
                    e["scale"] = round(min(max(scale, 0.4), 2.5), 3)
    return {"blocks": blocks, "math": math, "images": images}


def _val_w(element, path):
    found = element.find(path, NS)
    return found.get(W + "val") if found is not None else None


SUP = str.maketrans("0123456789+-=()n−", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ⁻")
SUB = str.maketrans("0123456789+-=()−", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎₋")


def sup_text(text):
    return text.translate(SUP) if all(c in "0123456789+-=()n−" for c in text) else f"$^{{\\text{{{text}}}}}$"


def sub_text(text):
    return text.translate(SUB) if all(c in "0123456789+-=()−" for c in text) else f"$_{{\\text{{{text}}}}}$"


def math_html(entry, block=False):
    """Markup for one formula entry from source_map["math"]: inline SVG, an image, or a gap notice."""
    svg = clean_svg(entry.get("svg", ""))
    alt = escape(entry.get("alt", "") or "formula")
    if svg:
        scale = entry.get("scale")
        style = (f'font-size:{scale}em;' if isinstance(scale, (int, float)) and 0.3 < scale < 3 else "")
        style += f'vertical-align:-{float(entry.get("baseline_em", 0)):.3f}em'
        return f'<span class="word-math{" display" if block else ""}" data-alt="{alt}" style="{style}">{svg}</span>'
    return ""


def _key(text):
    return re.sub(r"\s+|^#{1,6}", "", text or "")


def attach(source_map, raw, clear_translations=False):
    """Put Word formulas and table structure back into an existing source map.

    Paragraph IDs, order, translations and every other field stay as they are. Each Word
    paragraph is matched to the block whose text equals the paragraph's plain text (what the
    earlier importer kept). Paragraphs that hold only formulas become new equation blocks,
    inserted after the block they follow, with IDs like S0012-E1.
    """
    word = read_docx(raw)
    blocks = source_map.get("blocks") or []
    by_key = {}
    for b in blocks:
        by_key.setdefault(_key(b.get("original_text", "")), []).append(b)
    report = {"matched": 0, "added_equations": [], "unmatched": [], "stale_translations": [], "tables": 0}
    inserts, last = [], None
    used = set()
    for item in word["blocks"]:
        if item["type"] == "figure":
            continue
        has_math = bool(TOKEN_RE.search(item["text"]) or "$" in item["text"])
        key = _key(item.get("plain", ""))
        target = next((b for b in by_key.get(key, []) if id(b) not in used), None) if key else None
        if target is None and key and len(key) > 12:
            target = next((b for b in blocks if id(b) not in used and len(_key(b.get("original_text", ""))) > 12
                           and (key in _key(b.get("original_text", "")) or _key(b.get("original_text", "")) in key)), None)
        if target is not None:
            used.add(id(target))
            last = target
            report["matched"] += 1
            if item["type"] == "table":
                target["rows"] = item["rows"]
                report["tables"] += 1
            if has_math:
                target["original_text"] = item["text"]
                if target.get("translation") and not TOKEN_RE.search(target["translation"]) and TOKEN_RE.search(item["text"]):
                    report["stale_translations"].append(target["id"])
                    if clear_translations:
                        target["translation"] = ""
            continue
        if item["type"] == "equation" and last is not None:
            base = re.sub(r"-E\d+$", "", last["id"])
            n = sum(1 for _a, b in inserts if re.fullmatch(re.escape(base) + r"-E\d+", b["id"])) + 1
            block = {"id": f"{base}-E{n}", "type": "equation", "page": last.get("page"),
                     "original_text": item["text"], "translation": ""}
            inserts.append((last, block))
            eq = {"id": block["id"], "equation_number": item.get("number", "")}
            if item["text"].startswith("$") and "\u27e6" not in item["text"]:
                eq["latex"] = item["text"].strip("$ ")
            source_map.setdefault("equations", []).append(eq)
            report["added_equations"].append(block["id"])
            last = block
        elif has_math or item["type"] == "table":
            report["unmatched"].append(item.get("plain", "")[:60])
    for anchor, block in inserts:              # anchors are either old blocks or earlier inserts, in order
        blocks.insert(blocks.index(anchor) + 1, block)
    if all(type(b.get("order")) is int for b in blocks if b not in [x for _a, x in inserts]):
        for n, b in enumerate(blocks, start=1):
            b["order"] = n
    source_map["math"] = {**(source_map.get("math") or {}), **word["math"]}
    report["formulas"] = len(word["math"])
    report["not_converted"] = [k for k, v in word["math"].items() if not v.get("svg")]
    return source_map, word["images"], report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    at = sub.add_parser("attach", help="add Word formulas and tables to an existing source_map.json, keeping its IDs")
    at.add_argument("docx", type=Path)
    at.add_argument("--source-map", type=Path, required=True)
    at.add_argument("--output", type=Path, required=True, help="new source map, saved next to the old one")
    at.add_argument("--clear-stale-translations", action="store_true",
                    help="empty translations that lack the formulas, so translate_blocks.py fills them again")
    pv = sub.add_parser("preview", help="write each Word formula as SVG or LaTeX into a folder")
    pv.add_argument("docx", type=Path)
    pv.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.cmd == "attach":
        import json
        if args.output.resolve() == args.source_map.resolve():
            parser.error("--output must be a new file; keep the old source map as a backup")
        source = json.loads(args.source_map.read_text(encoding="utf-8-sig"))
        source, images, report = attach(source, args.docx.read_bytes(), args.clear_stale_translations)
        for name, data in images.items():
            target = args.output.parent / name
            if name.startswith("math/") and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        args.output.write_text(json.dumps(source, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{args.output}: {report['formulas']} MathType formulas, {report['matched']} paragraphs matched, "
              f"{report['tables']} tables, {len(report['added_equations'])} display equations added")
        if report["added_equations"]:
            print("New equation blocks:", ", ".join(report["added_equations"]))
        if report["stale_translations"]:
            print("Translations without the formulas (re-translate these):", ", ".join(report["stale_translations"]))
        if report["unmatched"]:
            print("Word passages with formulas that matched no block:", *report["unmatched"], sep="\n  ")
        if report["not_converted"]:
            print("Formulas left as images:", ", ".join(report["not_converted"]))
        return
    result = read_docx(args.docx.read_bytes())
    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for key, entry in result["math"].items():
        if entry.get("svg"):
            (args.out / f"{key}.svg").write_text(entry["svg"], encoding="utf-8")
            rows.append(f'<p>{key} <span style="font:20px serif">率 <span style="vertical-align:-{entry["baseline_em"]}em;display:inline-block">{entry["svg"]}</span>，</span></p>')
        else:
            rows.append(f"<p>{key} 未转换：{escape(entry.get('error', ''))}</p>")
    latex = [b["text"] for b in result["blocks"] if "$" in b.get("text", "")]
    (args.out / "index.html").write_text('<!doctype html><meta charset="utf-8"><title>公式预览</title>' + "".join(rows)
                                          + "<h2>Word 公式（LaTeX）</h2>" + "".join(f"<pre>{escape(t)}</pre>" for t in latex), encoding="utf-8")
    failed = [k for k, e in result["math"].items() if not e.get("svg")]
    print(f"{len(result['math'])} MathType objects, {len(failed)} not converted; {len(latex)} paragraphs with Word equations -> {args.out / 'index.html'}")


if __name__ == "__main__":
    main()
