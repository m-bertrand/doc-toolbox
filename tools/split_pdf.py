import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

import fitz


def find_qpdf() -> str | None:
    candidates = [
        shutil.which("qpdf"),
        "/opt/homebrew/bin/qpdf",
        "/usr/local/bin/qpdf",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def _get_page_count(path: Path, qpdf_bin: str | None) -> int:
    if qpdf_bin:
        res = subprocess.run(
            [qpdf_bin, "--show-npages", str(path)],
            capture_output=True,
            text=True,
        )
        if res.returncode in (0, 3) and res.stdout.strip().isdigit():
            return int(res.stdout.strip())
    with fitz.open(path) as doc:
        return len(doc)


def _repair_pdf_for_qpdf(src: Path, dst: Path, qpdf_bin: str | None, log: Callable[[str], None]) -> bool:
    gs_bin = shutil.which("gs") or next(
        (p for p in ("/opt/homebrew/bin/gs", "/usr/local/bin/gs") if os.path.isfile(p)),
        None,
    )
    if gs_bin:
        res = subprocess.run(
            [
                gs_bin,
                "-sDEVICE=pdfwrite",
                "-dNOPAUSE",
                "-dBATCH",
                "-dQUIET",
                f"-sOutputFile={dst}",
                str(src),
            ],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and dst.exists() and dst.stat().st_size > 0:
            log("  Réparation Ghostscript appliquée avant découpe qpdf.")
            return True

    if qpdf_bin:
        res = subprocess.run(
            [qpdf_bin, "--linearize", str(src), str(dst)],
            capture_output=True,
            text=True,
        )
        if res.returncode in (0, 3) and dst.exists() and dst.stat().st_size > 0:
            log("  Réécriture qpdf appliquée avant découpe.")
            return True
    return False


def _split_with_fitz(src: Path, start: int, end: int, out: Path) -> None:
    with fitz.open(src) as doc:
        part = fitz.open()
        part.insert_pdf(doc, from_page=start - 1, to_page=end - 1)
        part.save(out, garbage=4, deflate=True)
        part.close()


def run(file_path: str, options: dict, log: Callable[[str], None]) -> Path:
    path = Path(file_path).resolve()
    if path.suffix.lower() != ".pdf":
        log(f"Ignoré (pas un PDF) : {path.name}")
        return path.parent

    step = max(1, int(options.get("pages_per_chunk", 100)))
    qpdf_bin = find_qpdf()
    total = _get_page_count(path, qpdf_bin)

    if total <= step:
        log(f"{path.name} : {total} pages (<= {step}), aucune découpe nécessaire.")
        return path.parent

    n = (total + step - 1) // step
    balanced_step = (total + n - 1) // n
    log(f"{path.name} ({total} pages) -> {n} blocs équilibrés (~{balanced_step} pages/bloc)")

    with tempfile.TemporaryDirectory(prefix="doctoolbox_qpdf_") as tmpdir:
        source_for_qpdf = path
        repaired_candidate = Path(tmpdir) / "repaired.pdf"

        for i in range(1, n + 1):
            start = (i - 1) * balanced_step + 1
            end = min(i * balanced_step, total)
            out = path.with_name(f"{path.stem}_part{i:02d}_p{start}-{end}.pdf")

            ok = False
            if qpdf_bin:
                res = subprocess.run(
                    [qpdf_bin, str(source_for_qpdf), "--pages", ".", f"{start}-{end}", "--", str(out)],
                    capture_output=True,
                    text=True,
                )
                if res.returncode == 0 and out.exists() and out.stat().st_size > 0:
                    ok = True
                elif res.returncode == 3 and out.exists() and out.stat().st_size > 0:
                    log(f"  Avertissement qpdf sur {out.name} (fichier produit conservé).")
                    ok = True
                else:
                    if source_for_qpdf == path and _repair_pdf_for_qpdf(path, repaired_candidate, qpdf_bin, log):
                        source_for_qpdf = repaired_candidate
                        retry = subprocess.run(
                            [qpdf_bin, str(source_for_qpdf), "--pages", ".", f"{start}-{end}", "--", str(out)],
                            capture_output=True,
                            text=True,
                        )
                        if retry.returncode in (0, 3) and out.exists() and out.stat().st_size > 0:
                            ok = True

            if not ok:
                if out.exists():
                    out.unlink(missing_ok=True)
                _split_with_fitz(path, start, end, out)
                log(f"  Repli PyMuPDF utilisé pour {out.name}")

            log(f"  Créé : {out.name}")

    return path.parent
