import html
import os
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
import pymupdf as fitz


BLACK_COLORS = {"#000000", "#010101", "#111111"}


def int_to_hex(color_int: int) -> str:
    r = (color_int >> 16) & 255
    g = (color_int >> 8) & 255
    b = color_int & 255
    return f"#{r:02x}{g:02x}{b:02x}"


def parse_css_color(css_text: str) -> str | None:
    hex_match = re.search(r"color\s*:\s*(#[0-9a-fA-F]{3,6})", css_text)
    if hex_match:
        val = hex_match.group(1).lower()
        if len(val) == 4:
            val = "#" + "".join(c * 2 for c in val[1:])
        return val if val not in BLACK_COLORS else None

    rgb_match = re.search(
        r"color\s*:\s*rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", css_text
    )
    if rgb_match:
        r, g, b = (int(rgb_match.group(i)) for i in (1, 2, 3))
        val = f"#{r:02x}{g:02x}{b:02x}"
        return val if val not in BLACK_COLORS else None

    return None


def extract_css_classes(html_content: str) -> dict[str, dict]:
    styles: dict[str, dict] = {}
    for style_block in re.findall(r"<style[^>]*>([\s\S]*?)</style>", html_content, re.I):
        for selector, body in re.findall(r"([a-zA-Z0-9_.\-,\s]+)\{([^}]+)\}", style_block):
            color = parse_css_color(body)
            is_bold = bool(re.search(r"font-weight\s*:\s*(bold|[6-9]00)", body, re.I))
            is_italic = bool(re.search(r"font-style\s*:\s*italic", body, re.I))
            is_underline = bool(re.search(r"text-decoration\s*:\s*underline", body, re.I))
            if not any((color, is_bold, is_italic, is_underline)):
                continue
            for part in selector.split(","):
                cls_match = re.search(r"\.([a-zA-Z0-9_\-]+)", part)
                if cls_match:
                    styles[cls_match.group(1)] = {
                        "color": color,
                        "bold": is_bold,
                        "italic": is_italic,
                        "underline": is_underline,
                    }
    return styles


class RTFHtmlToMarkdown(HTMLParser):
    def __init__(self, css_classes: dict[str, dict], keep_styles: bool = True):
        super().__init__()
        self.css_classes = css_classes
        self.keep_styles = keep_styles
        self.parts: list[str] = []
        self.tag_stack: list[tuple[str, list[str]]] = []
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        tag = tag.lower()
        if tag in ("head", "style", "script"):
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return

        if tag == "br":
            self.parts.append("\n")
            return
        if tag == "li":
            self.parts.append("- ")
            return

        attr_map = dict(attrs)
        closers: list[str] = []

        if self.keep_styles:
            style_str = attr_map.get("style") or ""
            cls_names = (attr_map.get("class") or "").split()

            color = parse_css_color(style_str)
            is_bold = tag in ("b", "strong") or bool(re.search(r"font-weight\s*:\s*(bold|[6-9]00)", style_str, re.I))
            is_italic = tag in ("i", "em") or bool(re.search(r"font-style\s*:\s*italic", style_str, re.I))
            is_underline = tag == "u" or bool(re.search(r"text-decoration\s*:\s*underline", style_str, re.I))

            for cls in cls_names:
                info = self.css_classes.get(cls)
                if info:
                    color = color or info["color"]
                    is_bold = is_bold or info["bold"]
                    is_italic = is_italic or info["italic"]
                    is_underline = is_underline or info["underline"]

            if color:
                self.parts.append(f'<span style="color:{color}">')
                closers.append("</span>")
            if is_underline:
                self.parts.append("<u>")
                closers.append("</u>")
            if is_bold:
                self.parts.append("**")
                closers.append("**")
            if is_italic:
                self.parts.append("*")
                closers.append("*")

        self.tag_stack.append((tag, closers))

    def handle_endtag(self, tag: str):
        tag = tag.lower()
        if tag in ("head", "style", "script"):
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth > 0:
            return

        if self.tag_stack:
            _, closers = self.tag_stack.pop()
            for closer in reversed(closers):
                self.parts.append(closer)

        if tag == "p":
            self.parts.append("\n\n")
        elif tag == "li":
            self.parts.append("\n")

    def handle_data(self, data: str):
        if self.skip_depth == 0:
            self.parts.append(html.unescape(data).replace("\xa0", " "))

    def get_markdown(self) -> str:
        text = "".join(self.parts)
        text = re.sub(r"\*\*\*\*", "", text)
        text = re.sub(r"</u><u>", "", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()


def convert_rtf(path: Path, md_path: Path, keep_styles: bool) -> None:
    tmp_html = path.with_name(f"{path.stem}_tmp.html")
    try:
        subprocess.run(
            ["/usr/bin/textutil", "-convert", "html", str(path), "-output", str(tmp_html)],
            check=True,
        )
        content = tmp_html.read_text(encoding="utf-8")
    finally:
        if tmp_html.exists():
            os.remove(tmp_html)

    css_classes = extract_css_classes(content)
    parser = RTFHtmlToMarkdown(css_classes, keep_styles=keep_styles)
    parser.feed(content)
    md_path.write_text(parser.get_markdown(), encoding="utf-8")


def convert_pdf(path: Path, md_path: Path, keep_styles: bool) -> None:
    doc = fitz.open(str(path))
    out_text: list[str] = []

    try:
        for page in doc:
            lines_y = [
                d["rect"]
                for d in page.get_drawings()
                if d["rect"].height <= 4 and d["rect"].width > 3
            ]
            annots = (
                [a.rect for a in page.annots() if a.type[0] == 8]
                if page.annots()
                else []
            )
            all_underlines = lines_y + annots

            blocks = page.get_text("dict")["blocks"]
            for b in blocks:
                if "lines" not in b:
                    continue
                for line in b["lines"]:
                    spans_formatted = []
                    for span in line["spans"]:
                        txt = span["text"]
                        if not txt:
                            continue

                        if not keep_styles:
                            spans_formatted.append(txt)
                            continue

                        font_lower = span["font"].lower()
                        flags = span["flags"]

                        is_bold = (
                            "bold" in font_lower
                            or "black" in font_lower
                            or bool(flags & 2**4)
                        )
                        is_italic = (
                            "italic" in font_lower
                            or "oblique" in font_lower
                            or bool(flags & 2**1)
                        )

                        bbox = fitz.Rect(span["bbox"])
                        under_zone = fitz.Rect(bbox.x0, bbox.y1 - 2, bbox.x1, bbox.y1 + 4)
                        is_underlined = any(
                            u.intersects(under_zone)
                            or (
                                bbox.x0 <= u.x1
                                and bbox.x1 >= u.x0
                                and abs(u.y0 - bbox.y1) <= 3
                            )
                            for u in all_underlines
                        )

                        color_int = span.get("color", 0)
                        hex_color = int_to_hex(color_int)
                        has_color = color_int != 0 and hex_color not in BLACK_COLORS

                        match = re.match(r"^(\s*)(.*?)(\s*)$", txt, re.DOTALL)
                        leading_ws, core_txt, trailing_ws = (
                            match.groups() if match else ("", txt, "")
                        )

                        if core_txt:
                            res = core_txt
                            if is_italic:
                                res = f"*{res}*"
                            if is_bold:
                                res = f"**{res}**"
                            if is_underlined:
                                res = f"<u>{res}</u>"
                            if has_color:
                                res = f'<span style="color:{hex_color}">{res}</span>'
                            spans_formatted.append(f"{leading_ws}{res}{trailing_ws}")
                        else:
                            spans_formatted.append(txt)

                    line_str = "".join(spans_formatted).rstrip()
                    line_str = re.sub(r"\*\*\*\*", "", line_str)
                    line_str = re.sub(r"</u><u>", "", line_str)
                    line_str = re.sub(r"\*\*(\s+)\*\*", r"\1", line_str)

                    if out_text and out_text[-1] in ("⁃", "-", "•"):
                        out_text[-1] = f"{out_text[-1]} {line_str.lstrip()}"
                    else:
                        out_text.append(line_str)
                out_text.append("")
    finally:
        doc.close()

    md_path.write_text("\n".join(out_text), encoding="utf-8")


def run(file_path: str, options: dict, log: Callable[[str], None]) -> Path:
    path = Path(file_path).resolve()
    ext = path.suffix.lower()
    keep_styles = bool(options.get("keep_styles", True))
    md_path = path.with_suffix(".md")

    if ext == ".rtf":
        convert_rtf(path, md_path, keep_styles=keep_styles)
        log(f"RTF converti : {md_path.name}")
    elif ext == ".pdf":
        convert_pdf(path, md_path, keep_styles=keep_styles)
        log(f"PDF converti : {md_path.name}")
    else:
        log(f"Ignoré (format non pris en charge) : {path.name}")

    return path.parent
