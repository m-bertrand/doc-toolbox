from pathlib import Path
from typing import Callable
import pymupdf as fitz


def parse_ranges(spec: str, total: int) -> list[int]:
    indices: list[int] = []
    cleaned = spec.replace(";", ",")
    for raw_part in cleaned.split(","):
        part = raw_part.strip().lower()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = [s.strip() for s in part.split("-", 1)]
            start = int(start_s) if start_s else 1
            end = total if end_s in ("", "fin", "end") else int(end_s)
            if start < 1 or end > total or start > end:
                raise ValueError(f"Plage invalide '{raw_part.strip()}' (le PDF a {total} pages).")
            indices.extend(range(start - 1, end))
        else:
            page = int(part)
            if page < 1 or page > total:
                raise ValueError(f"Page {page} hors limites (le PDF a {total} pages).")
            indices.append(page - 1)
    return indices


def run(file_path: str, options: dict, log: Callable[[str], None]) -> Path:
    path = Path(file_path).resolve()
    if path.suffix.lower() != ".pdf":
        log(f"Ignoré (pas un PDF) : {path.name}")
        return path.parent

    spec = (options.get("pages") or "").strip()
    if not spec:
        raise ValueError("Indique au moins une plage de pages (ex. 1-10, 15, 20-fin).")

    action = options.get("action", "Extraire ces pages")

    with fitz.open(str(path)) as doc:
        total = len(doc)
        selected = parse_ranges(spec, total)

        if action == "Supprimer ces pages":
            to_drop = set(selected)
            keep = [i for i in range(total) if i not in to_drop]
            if not keep:
                raise ValueError("Cette sélection supprimerait toutes les pages du document.")
            suffix = "_epure"
        else:
            keep = selected
            if not keep:
                raise ValueError("Aucune page sélectionnée.")
            suffix = "_extrait"

        out_path = path.with_name(f"{path.stem}{suffix}.pdf")
        out_doc = fitz.open()
        try:
            for idx in keep:
                out_doc.insert_pdf(doc, from_page=idx, to_page=idx)
            out_doc.save(str(out_path), garbage=3, deflate=True)
        finally:
            out_doc.close()

    log(f"{path.name} -> {out_path.name} ({len(keep)} page(s) conservée(s) sur {total})")
    return path.parent
