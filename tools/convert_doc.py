import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

import fitz


def _find_ebook_convert() -> str | None:
    candidates = [
        shutil.which("ebook-convert"),
        "/Applications/calibre.app/Contents/MacOS/ebook-convert",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def _find_pandoc() -> str | None:
    return shutil.which("pandoc") or next(
        (p for p in ("/opt/homebrew/bin/pandoc", "/usr/local/bin/pandoc") if os.path.isfile(p)),
        None,
    )


def run(file_path: str, options: dict, log: Callable[[str], None]) -> Path:
    src = Path(file_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Fichier introuvable : {src}")

    target_fmt = str(options.get("format", "epub")).lower().lstrip(".")
    with_toc = bool(options.get("toc", True))
    src_ext = src.suffix.lower().lstrip(".")
    out = src.with_suffix(f".{target_fmt}")

    if target_fmt == "epub":
        if src_ext == "pdf":
            calibre = _find_ebook_convert()
            if calibre:
                cmd = [calibre, str(src), str(out)]
                if with_toc:
                    cmd += ["--level1-toc", "//h:h1"]
                subprocess.run(cmd, check=True)
                log(f"EPUB créé (Calibre) : {out.name}")
                return out.parent
            pandoc = _find_pandoc()
            if not pandoc:
                raise RuntimeError("Ni ebook-convert (Calibre) ni pandoc n'est disponible pour PDF -> EPUB.")
            cmd = [pandoc, str(src), "-o", str(out)]
            if with_toc:
                cmd.append("--toc")
            subprocess.run(cmd, check=True)
            log(f"EPUB créé (pandoc) : {out.name}")
            return out.parent

        pandoc = _find_pandoc()
        if not pandoc:
            raise RuntimeError("pandoc est requis pour convertir vers EPUB.")
        cmd = [pandoc, str(src), "-o", str(out)]
        if with_toc:
            cmd.append("--toc")
        subprocess.run(cmd, check=True)
        log(f"EPUB créé : {out.name}")
        return out.parent

    if target_fmt == "txt" and src_ext == "pdf":
        with fitz.open(src) as doc:
            text = "\n\n".join(page.get_text("text") for page in doc)
        out.write_text(text, encoding="utf-8")
        log(f"TXT créé (PyMuPDF) : {out.name}")
        return out.parent

    pandoc = _find_pandoc()
    if not pandoc:
        raise RuntimeError(f"pandoc est requis pour convertir vers .{target_fmt}")
    cmd = [pandoc, str(src), "-o", str(out)]
    if target_fmt in ("html", "docx") and with_toc:
        cmd.append("--toc")
    subprocess.run(cmd, check=True)
    log(f"{target_fmt.upper()} créé : {out.name}")
    return out.parent
