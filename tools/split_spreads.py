from pathlib import Path
from typing import Callable
import pymupdf as fitz


def run(file_path: str, options: dict, log: Callable[[str], None]) -> Path:
    path = Path(file_path).resolve()
    if path.suffix.lower() != ".pdf":
        log(f"Ignoré (pas un PDF) : {path.name}")
        return path.parent

    landscape_only = bool(options.get("landscape_only", True))
    skip_first = bool(options.get("skip_first", False))
    skip_last = bool(options.get("skip_last", False))
    rtl = bool(options.get("rtl", False))
    trim_pct = int(options.get("margin_trim_pct", 0)) / 100.0

    out_path = path.with_name(f"{path.stem}_scinde.pdf")
    split_count = 0

    with fitz.open(str(path)) as src:
        total = len(src)
        out_doc = fitz.open()
        try:
            for i, page in enumerate(src):
                rect = page.rect
                w, h = rect.width, rect.height
                dx = w * trim_pct
                dy = h * trim_pct

                is_skipped = (skip_first and i == 0) or (skip_last and i == total - 1)
                should_split = (not is_skipped) and (w > h if landscape_only else True)

                if should_split:
                    mid_x = (rect.x0 + rect.x1) / 2.0
                    left_clip = fitz.Rect(rect.x0 + dx, rect.y0 + dy, mid_x, rect.y1 - dy)
                    right_clip = fitz.Rect(mid_x, rect.y0 + dy, rect.x1 - dx, rect.y1 - dy)
                    halves = [right_clip, left_clip] if rtl else [left_clip, right_clip]

                    for clip in halves:
                        new_p = out_doc.new_page(width=clip.width, height=clip.height)
                        new_p.show_pdf_page(new_p.rect, src, i, clip=clip)
                    split_count += 1
                else:
                    clip = fitz.Rect(rect.x0 + dx, rect.y0 + dy, rect.x1 - dx, rect.y1 - dy)
                    new_p = out_doc.new_page(width=clip.width, height=clip.height)
                    new_p.show_pdf_page(new_p.rect, src, i, clip=clip)

            out_doc.save(str(out_path), garbage=3, deflate=True)
            final_pages = len(out_doc)
        finally:
            out_doc.close()

    log(f"{path.name} : {split_count} double(s) page(s) scindée(s) -> {out_path.name} ({final_pages} pages)")
    return path.parent
