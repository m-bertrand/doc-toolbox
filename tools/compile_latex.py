import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Callable


def _find_bin(name: str, extra_dirs: list[str]) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for d in extra_dirs:
        candidate = Path(d) / name
        if candidate.is_file():
            return str(candidate)
    return None


def _build_env() -> dict[str, str]:
    env = os.environ.copy()
    extra = ["/Library/TeX/texbin", "/opt/homebrew/bin", "/usr/local/bin"]
    current = env.get("PATH", "")
    parts = [p for p in [*extra, *current.split(":")] if p]
    env["PATH"] = ":".join(dict.fromkeys(parts))
    return env


def _run_cmd(cmd: list[str], cwd: Path, env: dict[str, str], log: Callable[[str], None]) -> tuple[int, str]:
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    for line in combined.splitlines()[-15:]:
        if line.strip():
            log(f"  {line}")
    return proc.returncode, combined


def _extract_log_errors(log_path: Path) -> str:
    if not log_path.is_file():
        return ""
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    out: list[str] = []
    for i, line in enumerate(lines):
        if line.startswith("!"):
            out.extend(lines[i : i + 3])
    return "\n".join(out[:30])


def run(file_path: str, options: dict, log: Callable[[str], None]) -> Path:
    src = Path(file_path).resolve()
    if src.suffix.lower() != ".tex":
        log(f"Ignoré (pas un .tex) : {src.name}")
        return src.parent
    if not src.is_file():
        raise FileNotFoundError(f"Le fichier '{src}' n'existe pas.")

    save_drive = bool(options.get("save_drive", False))
    remote_root = str(options.get("remote_root", "gdrive:Sauvegardes_textes_recherche")).rstrip("/")

    work_dir = src.parent
    base = src.stem
    env = _build_env()

    lualatex = _find_bin("lualatex", ["/Library/TeX/texbin"])
    biber = _find_bin("biber", ["/Library/TeX/texbin"])
    makeindex = _find_bin("makeindex", ["/Library/TeX/texbin"])
    if not lualatex:
        raise FileNotFoundError("lualatex introuvable (vérifiez MacTeX / /Library/TeX/texbin).")

    log(f"Début de la compilation LaTeX sur {src.name} (Passe 1)...")
    rc, _ = _run_cmd([lualatex, "-interaction=nonstopmode", src.name], work_dir, env, log)
    if rc != 0:
        err = _extract_log_errors(work_dir / f"{base}.log")
        raise RuntimeError(f"Erreur critique lors de la première passe lualatex :\n{err}")

    bcf_path = work_dir / f"{base}.bcf"
    if bcf_path.is_file():
        if not biber:
            raise FileNotFoundError(f"{bcf_path.name} détecté mais biber est introuvable.")
        log(f"Exécution de biber sur {base}...")
        rc, _ = _run_cmd([biber, base], work_dir, env, log)
        if rc != 0:
            raise RuntimeError(f"Erreur lors de l'exécution de biber sur {base}.")

    idx_path = work_dir / f"{base}.idx"
    if idx_path.is_file():
        if not makeindex:
            raise FileNotFoundError(f"{idx_path.name} détecté mais makeindex est introuvable.")
        log(f"Exécution de makeindex sur {idx_path.name}...")
        rc, _ = _run_cmd([makeindex, idx_path.name], work_dir, env, log)
        if rc != 0:
            raise RuntimeError(f"Erreur lors de l'exécution de makeindex sur {idx_path.name}.")
    else:
        log(f"Avertissement : fichier {idx_path.name} introuvable, index non généré.")

    log("Passes de finalisation lualatex...")
    for pass_num in (2, 3):
        rc, _ = _run_cmd([lualatex, "-interaction=nonstopmode", src.name], work_dir, env, log)
        if rc != 0:
            err = _extract_log_errors(work_dir / f"{base}.log")
            raise RuntimeError(f"Erreur lors de la passe {pass_num} lualatex :\n{err}")

    log("Compilation terminée avec succès.")

    if save_drive:
        rclone = _find_bin("rclone", ["/opt/homebrew/bin", "/usr/local/bin"])
        if not rclone:
            raise FileNotFoundError("rclone introuvable pour la sauvegarde Drive.")

        date_prefix = datetime.now().strftime("%Y-%m-%d")
        target_folder = f"{date_prefix}_{work_dir.name}"
        remote_path = f"{remote_root}/{target_folder}"

        log(f"Sauvegarde rclone vers {remote_path}...")
        rc, _ = _run_cmd(
            [
                rclone,
                "copy",
                ".",
                remote_path,
                "--include",
                "*.tex",
                "--include",
                "*.bib",
                "--include",
                "*.pdf",
                "--exclude",
                "*",
            ],
            work_dir,
            env,
            log,
        )
        if rc != 0:
            raise RuntimeError(f"Erreur lors de la sauvegarde rclone vers {remote_path}.")
        log(f"Sauvegarde réussie dans {remote_path}.")

    return work_dir
