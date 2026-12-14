from pathlib import Path
from typing import Callable
import pymupdf as fitz


def run(file_paths: list[str], options: dict, log: Callable[[str], None]) -> Path:
    pdfs = [Path(p).resolve() for p in file_paths if Path(p).suffix.lower() == ".pdf"]
    if len(pdfs) < 2:
        log("Il faut au moins 2 fichiers PDF pour effectuer une fusion.")
        return Path(file_paths[0]).resolve().parent

    custom_name = (options.get("output_name") or "").strip()
    if custom_name:
        if not custom_name.lower().endswith(".pdf"):
            custom_name += ".pdf"
        out_path = pdfs[0].parent / custom_name
    else:
        out_path = pdfs[0].with_name(f"{pdfs[0].stem}_fusion.pdf")

    add_bookmarks = bool(options.get("add_bookmarks", True))

    out_doc = fitz.open()
    toc: list = []
    page_offset = 0

    try:
        for pdf in pdfs:
            with fitz.open(str(pdf)) as src:
                count = len(src)
                out_doc.insert_pdf(src)
                log(f"  + {pdf.name} ({count} pages)")

                if add_bookmarks:
                    toc.append([1, pdf.stem, page_offset + 1])
                    prev_level = 1
                    for item in src.get_toc():
                        lvl, title, pno = item[0], item[1], item[2]
                        if pno < 1:
                            continue
                        new_lvl = min(lvl + 1, prev_level + 1)
                        toc.append([new_lvl, title, pno + page_offset])
                        prev_level = new_lvl

                page_offset += count

        if add_bookmarks and toc:
            out_doc.set_toc(toc)

        out_doc.save(str(out_path), garbage=3, deflate=True)
        log(f"Fusion réussie ({page_offset} pages) : {out_path.name}")
    finally:
        out_doc.close()

    return out_path.parent
