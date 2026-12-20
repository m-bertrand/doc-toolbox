from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

WATCH_FOLDERS: list[tuple[str, str, Path]] = [
    ("scan_philo", "Philosophie", Path("/Users/mathisbertrand/Downloads/Philosophie")),
    ("scan_ses", "SES", Path("/Users/mathisbertrand/Downloads/SES")),
    ("scan_recherche", "Recherche", Path("/Users/mathisbertrand/Downloads/Recherche")),
]

DEFAULT_FILTER_RULES = """\
# Règle absolue : ne jamais exclure un .skim
+ *.skim
+ **/*.skim

# Toujours ignorer les fichiers temporaires Drive / Office / système
- .tmp.driveupload/**
- .DS_Store
- ~$*
- .git/**
- __pycache__/**
- inutile/**
- pas utile/**

# Exclure les auxiliaires de compilation LaTeX
- *.aux
- *.bbl
- *.bcf
- *.blg
- *.log
- *.out
- *.synctex.gz
- *.synctex(busy).gz
- *.toc
- *.run.xml

# Garder les annotations, travaux perso, copies, rapports, fiches et sources éditées
+ *.md
+ *.tex
+ *.bib
+ *.rtf
+ *.rtfd/**
+ **/*fiche*
+ **/*copie*
+ **/*rapport*
+ **/*Projet*
+ **/*projet*
+ **/*Memoire*
+ **/*Bertrand*
+ **/*plan*
+ **/*resume*
+ **/*résumé*

# Tout le reste est exclu en niveau 1
- *
"""


def _resolve_rclone() -> str | None:
    found = shutil.which("rclone")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/rclone", "/usr/local/bin/rclone"):
        if Path(candidate).exists():
            return candidate
    return None


def _sanitize_remote_path(raw: str) -> str:
    cleaned = raw.strip().strip("/")
    return cleaned or "Sauvegardes_Downloads_Critiques"


def _apply_date_to_remote_base(base: str, mode: str, stamp_day: str, stamp_run: str) -> str:
    mode_norm = (mode or "day").strip().lower()
    if mode_norm == "none":
        return base
    suffix = stamp_run if mode_norm == "run" else stamp_day
    if re.search(r"_\d{4}-\d{2}-\d{2}(?:_\d{2}-\d{2}-\d{2})?$", base):
        return base
    return f"{base}_{suffix}"


def _write_filter_file(custom_path: str) -> tuple[Path, bool]:
    if custom_path.strip():
        p = Path(custom_path.strip()).expanduser()
        if p.exists():
            return p, False
    tmp = tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".txt",
        prefix="rclone_critique_",
        encoding="utf-8",
        delete=False,
    )
    tmp.write(DEFAULT_FILTER_RULES)
    tmp.close()
    return Path(tmp.name), True


def _build_flattened_stage(
    rclone_bin: str,
    src_dir: Path,
    filter_path: Path,
    log,
) -> Path:
    """Copie localement dans un dossier temporaire en gardant <XXX>/<fichier> (et _RACINE/ pour les .skim isolés)."""
    stage_root = Path(tempfile.mkdtemp(prefix="rclone_flat_"))
    list_proc = subprocess.run(
        [
            rclone_bin,
            "lsf",
            "--files-only",
            "--recursive",
            "--filter-from",
            str(filter_path),
            str(src_dir),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if list_proc.returncode != 0:
        raise RuntimeError(list_proc.stderr.strip() or "échec rclone lsf pour aplatissement")

    used_names: dict[str, int] = {}
    kept_skims = 0
    for rel in list_proc.stdout.splitlines():
        rel = rel.strip()
        if not rel:
            continue
        parts = Path(rel).parts
        src_file = src_dir / rel
        if not src_file.is_file():
            continue

        is_skim = src_file.suffix.lower() == ".skim"
        if len(parts) < 2:
            if not is_skim:
                continue
            top_dir = "_RACINE"
        else:
            top_dir = parts[0]

        filename = parts[-1]
        dest_dir = stage_root / top_dir
        dest_dir.mkdir(parents=True, exist_ok=True)

        key = f"{top_dir}/{filename}".lower()
        if key in used_names:
            used_names[key] += 1
            stem = Path(filename).stem
            suffix = Path(filename).suffix
            filename = f"{stem}__{used_names[key]}{suffix}"
        else:
            used_names[key] = 0

        shutil.copy2(src_file, dest_dir / filename)
        if is_skim:
            kept_skims += 1

    log(f"  Staging aplati préparé : {stage_root} ({len(used_names)} entrée(s), {kept_skims} .skim)")
    return stage_root


def run(file_paths: list[str], options: dict, log) -> str:
    rclone_bin = _resolve_rclone()
    if not rclone_bin:
        raise RuntimeError("rclone est introuvable (installez-le via Homebrew ou vérifiez le PATH).")

    remote = (options.get("remote") or "gdrive:").strip()
    if not remote.endswith(":"):
        remote = f"{remote}:"

    now = datetime.now()
    stamp_day = now.strftime("%Y-%m-%d")
    stamp_run = now.strftime("%Y-%m-%d_%H-%M-%S")
    mode_tag = "dryrun" if bool(options.get("dry_run", True)) else "live"

    raw_base = _sanitize_remote_path(options.get("remote_base", "Sauvegardes_Downloads_Critiques"))
    date_mode = str(options.get("date_remote_mode", "day"))
    remote_base = _apply_date_to_remote_base(raw_base, date_mode, stamp_day, stamp_run)

    filter_file_opt = options.get("filter_file", "")
    dry_run = bool(options.get("dry_run", True))
    transfers = max(1, min(int(options.get("transfers", 2)), 4))
    checkers = max(1, int(options.get("checkers", 8)))
    max_depth = int(options.get("max_depth", 0))
    flatten_to_top_subdir = bool(options.get("flatten_to_top_subdir", True))
    use_fast_list = bool(options.get("fast_list", True))
    log_level = (options.get("log_level") or "INFO").strip().upper()

    selected_folders = [
        (label, folder)
        for key, label, folder in WATCH_FOLDERS
        if options.get(key, True)
    ]
    if not selected_folders:
        log("Aucun dossier sélectionné.")
        return ""

    log_dir = Path.home() / "Downloads"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"rclone_critique_{stamp_run}_{mode_tag}.log"

    filter_path, is_temp = _write_filter_file(filter_file_opt)
    if is_temp:
        log(f"Filtre critique par défaut utilisé (temporaire) : {filter_path}")
    else:
        log(f"Filtre critique utilisé : {filter_path}")

    depth_label = "illimitée" if max_depth <= 0 else str(max_depth)
    mode_label = "ESSAI À BLANC (--dry-run)" if dry_run else "SAUVEGARDE RÉELLE"
    log(
        f"Mode : {mode_label} | Cible : {remote}{remote_base}/ | "
        f"Profondeur max : {depth_label} | Aplatissement XXX/ : {flatten_to_top_subdir}"
    )

    errors = 0
    stage_dirs: list[Path] = []
    try:
        for label, src_dir in selected_folders:
            if not src_dir.exists():
                log(f"Attention : dossier local introuvable ({src_dir})")
                continue

            dst = f"{remote}{remote_base}/{label}"
            if flatten_to_top_subdir:
                stage_dir = _build_flattened_stage(rclone_bin, src_dir, filter_path, log)
                stage_dirs.append(stage_dir)
                source_arg = str(stage_dir)
                filter_args: list[str] = []
            else:
                source_arg = str(src_dir)
                filter_args = ["--filter-from", str(filter_path)]

            cmd = [
                rclone_bin,
                "copy",
                source_arg,
                dst,
                *filter_args,
                "--update",
                "--transfers",
                str(transfers),
                "--checkers",
                str(checkers),
                "--tpslimit",
                "8",
                "--retries",
                "3",
                "--low-level-retries",
                "10",
                "--log-file",
                str(log_file),
                "--log-level",
                log_level,
                "--stats",
                "10s",
            ]
            if not flatten_to_top_subdir and max_depth > 0:
                cmd.extend(["--max-depth", str(max_depth)])
            if use_fast_list:
                cmd.append("--fast-list")
            if dry_run:
                cmd.append("--dry-run")

            log(f"\n--- {label} -> {dst} ---")
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if proc.stdout.strip():
                for line in proc.stdout.strip().splitlines()[-15:]:
                    log(f"  {line}")
            if proc.returncode != 0:
                errors += 1
                err_msg = proc.stderr.strip() or f"code retour {proc.returncode}"
                log(f"  Erreur rclone ({label}) : {err_msg}")
            else:
                log(f"  OK ({label})")
    finally:
        if is_temp:
            try:
                os.unlink(filter_path)
            except OSError:
                pass
        for stage_dir in stage_dirs:
            shutil.rmtree(stage_dir, ignore_errors=True)

    log(f"\nJournal rclone : {log_file}")
    if errors:
        raise RuntimeError(f"{errors} dossier(s) en erreur lors de l'exécution rclone.")

    return str(log_dir)