import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

import fitz

from . import doc_to_md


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

    source_opt = str(options.get("source_format", "auto")).lower().lstrip(".")
    src_ext = src.suffix.lower().lstrip(".")

    if source_opt != "auto" and src_ext != source_opt:
        log(f"Avertissement : {src.name} a l'extension .{src_ext}, traitement forcé en .{source_opt}.")
        src_ext = source_opt

    target_fmt = str(options.get("format", "md")).lower().lstrip(".")
    with_toc = bool(options.get("toc", True))
    keep_styles = bool(options.get("keep_styles", True))
    allow_overwrite = bool(options.get("allow_overwrite_same_ext", False))

    out = src.with_suffix(f".{target_fmt}")
    if out == src:
        if allow_overwrite:
            out = src.with_name(f"{src.stem}_converti.{target_fmt}")
        else:
            raise ValueError(
                f"Format cible identique à la source ({src.name}). Changez le format cible."
            )

    if target_fmt == "md":
        if src_ext in ("rtf", "pdf"):
            if src_ext == "rtf":
                doc_to_md.convert_rtf(src, out, keep_styles=keep_styles)
            else:
                doc_to_md.convert_pdf(src, out, keep_styles=keep_styles)
            log(f"MD créé (styles préservés={keep_styles}) : {out.name}")
            return out.parent

        pandoc = _find_pandoc()
        if not pandoc:
            raise RuntimeError(f"pandoc est requis pour convertir .{src_ext} vers .md")
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_src = Path(tmpdir) / f"{src.stem}.{src_ext}"
            shutil.copy2(src, tmp_src)
            subprocess.run([pandoc, str(tmp_src), "-o", str(out)], check=True)
        log(f"MD créé (pandoc) : {out.name}")
        return out.parent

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
            raise RuntimeError("pandoc (ou Calibre pour PDF) est requis pour convertir vers EPUB.")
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