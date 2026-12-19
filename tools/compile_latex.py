from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def _ensure_tex_path() -> None:
    extra = ["/Library/TeX/texbin", "/opt/homebrew/bin", "/usr/local/bin"]
    current = os.environ.get("PATH", "")
    parts = current.split(":") if current else []
    changed = False
    for p in extra:
        if Path(p).is_dir() and p not in parts:
            parts.insert(0, p)
            changed = True
    if changed:
        os.environ["PATH"] = ":".join(parts)


def _run_cmd(cmd: list[str], cwd: Path, log) -> tuple[int, str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        text=True,
        capture_output=True,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    for line in out.splitlines():
        if line.strip():
            log(line)
    return proc.returncode, out


def run(file_path: str, options: dict, log) -> str:
    _ensure_tex_path()

    tex_path = Path(file_path).resolve()
    if tex_path.suffix.lower() != ".tex":
        raise ValueError(f"Fichier non .tex : {tex_path.name}")
    if not tex_path.is_file():
        raise FileNotFoundError(f"Fichier introuvable : {tex_path}")

    if shutil.which("lualatex") is None:
        raise RuntimeError("lualatex introuvable dans le PATH.")

    cwd = tex_path.parent
    base = tex_path.stem
    log_file = cwd / f"{base}.log"
    blg_file = cwd / f"{base}.blg"
    bcf_file = cwd / f"{base}.bcf"
    idx_file = cwd / f"{base}.idx"

    if options.get("force_bib", False):
        for ext in (".bbl", ".bcf", ".run.xml"):
            p = cwd / f"{base}{ext}"
            if p.exists():
                p.unlink()
        log("Nettoyage des fichiers biblatex (.bbl, .bcf, .run.xml).")

    if options.get("quick_mode", False):
        log(f"Compilation rapide (passe unique LuaLaTeX) : {tex_path.name}")
        rc, _ = _run_cmd(
            ["lualatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
            cwd,
            log,
        )
        if rc != 0:
            if log_file.exists():
                lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
                for i, line in enumerate(lines):
                    if line.startswith("!"):
                        log("\n".join(lines[i : i + 3]))
            raise RuntimeError("Erreur critique lors de la compilation rapide LuaLaTeX.")
        if options.get("clean_aux", False):
            exts = (
                ".aux", ".log", ".out", ".toc", ".lof", ".lot",
                ".bcf", ".blg", ".run.xml", ".idx", ".ilg", ".ind",
                ".nav", ".snm", ".vrb", ".fdb_latexmk", ".fls",
            )
            for ext in exts:
                p = cwd / f"{base}{ext}"
                if p.exists():
                    p.unlink()
            log("🧹 Fichiers auxiliaires nettoyés.")
        return str(cwd)

    log(f"Passe 1 LuaLaTeX : {tex_path.name}")
    rc, _ = _run_cmd(
        ["lualatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
        cwd,
        log,
    )
    if rc != 0:
        if log_file.exists():
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            for i, line in enumerate(lines):
                if line.startswith("!"):
                    log("\n".join(lines[i : i + 4]))
        raise RuntimeError("Erreur critique lors de la première passe LuaLaTeX.")

    if not options.get("no_bib", False) and bcf_file.exists():
        if shutil.which("biber") is None:
            raise RuntimeError("biber introuvable dans le PATH.")
        log("Exécution de Biber...")
        rc, _ = _run_cmd(["biber", base], cwd, log)
        if rc != 0:
            bbl_file = cwd / f"{base}.bbl"
            if bbl_file.exists():
                bbl_file.unlink()
            raise RuntimeError("Erreur Biber (ancien .bbl supprimé).")
        if blg_file.exists():
            blg_txt = blg_file.read_text(encoding="utf-8", errors="replace")
            warns = [l for l in blg_txt.splitlines() if "WARN -" in l]
            if warns:
                log(f"⚠️ {len(warns)} avertissement(s) Biber.")

    if not options.get("no_idx", False):
        if idx_file.exists() and shutil.which("makeindex") is not None:
            log("Exécution de makeindex...")
            rc, _ = _run_cmd(["makeindex", idx_file.name], cwd, log)
            if rc != 0 and options.get("strict_idx", False):
                raise RuntimeError("Erreur makeindex.")
        else:
            log(f"ℹ️ Aucun fichier {base}.idx (index ignoré).")

    passes = 0
    while passes < 2:
        passes += 1
        log(f"Passe de finalisation LuaLaTeX ({passes}/2)...")
        rc, _ = _run_cmd(
            ["lualatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
            cwd,
            log,
        )
        if rc != 0:
            raise RuntimeError("Erreur lors de la finalisation LuaLaTeX.")
        if log_file.exists() and not bcf_file.exists():
            log_txt = log_file.read_text(encoding="utf-8", errors="replace")
            if "Rerun to get" not in log_txt and "There were undefined references" not in log_txt:
                break

    if options.get("clean_aux", False):
        exts = (
            ".aux", ".log", ".out", ".toc", ".lof", ".lot",
            ".bcf", ".blg", ".run.xml", ".idx", ".ilg", ".ind",
            ".nav", ".snm", ".vrb", ".fdb_latexmk", ".fls",
        )
        for ext in exts:
            p = cwd / f"{base}{ext}"
            if p.exists():
                p.unlink()
        log("🧹 Fichiers auxiliaires nettoyés.")

    return str(cwd)