from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
import subprocess
import unicodedata

REMOTE = "gdrive:"
TREE_FILE = Path.home() / "drive_tree.txt"
MAX_CACHE_AGE_HOURS = 24  # 0 pour forcer la mise à jour à chaque lancement

SOURCES = [
    ("Philosophie", Path("/Users/mathisbertrand/Downloads/Philosophie")),
    ("SES", Path("/Users/mathisbertrand/Downloads/SES")),
    ("Recherche", Path("/Users/mathisbertrand/Downloads/Recherche")),
]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return s


def refresh_drive_tree(tree_path: Path, force: bool = False, max_age_hours: float = MAX_CACHE_AGE_HOURS) -> bool:
    if not force and max_age_hours > 0 and tree_path.exists():
        age_hours = (datetime.now().timestamp() - tree_path.stat().st_mtime) / 3600
        if age_hours < max_age_hours:
            print(f"Cache arborescence récent ({age_hours:.1f} h) : {tree_path}")
            return True

    tmp_path = tree_path.with_suffix(".txt.tmp")
    cmd = [
        "rclone",
        "lsf",
        REMOTE,
        "--dirs-only",
        "--recursive",
        "--max-depth",
        "4",
        "--fast-list",
    ]
    print("Mise à jour de l'arborescence Drive...")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    except OSError as exc:
        print(f"Échec rclone ({exc}), repli sur le cache existant.")
        return tree_path.exists()

    if proc.returncode != 0 or not proc.stdout.strip():
        err = proc.stderr.strip() or f"code {proc.returncode}"
        print(f"Mise à jour Drive impossible ({err}), repli sur le cache existant.")
        return tree_path.exists()

    tmp_path.write_text(proc.stdout, encoding="utf-8")
    tmp_path.replace(tree_path)
    print(f"Arborescence Drive mise à jour : {tree_path}")
    return True


def load_authors(tree_path: Path) -> dict[str, list[str]]:
    authors: dict[str, list[str]] = {}
    if not tree_path.exists():
        return authors
    for raw in tree_path.read_text(encoding="utf-8", errors="replace").splitlines():
        d = raw.strip().strip("/")
        parts = d.split("/")
        if len(parts) == 3 and parts[0] in ("Philosophie", "SES") and parts[1] == "1. Auteurs":
            authors.setdefault(norm(parts[2]), []).append(d)
    return authors


def main() -> None:
    if not refresh_drive_tree(TREE_FILE, force=True):
        raise RuntimeError("Aucune arborescence Drive disponible (ni mise à jour ni cache).")

    authors = load_authors(TREE_FILE)
    plan_lines = ["status\tsource_root\tauthor_dir_local\tskim_path\tdrive_target_dir"]
    by_target: dict[str, list[Path]] = {}
    counts: dict[str, int] = {}

    for label, root in SOURCES:
        if not root.exists():
            continue
        for skim in sorted(root.rglob("*")):
            if not skim.is_file() or skim.suffix.lower() != ".skim":
                continue
            rel = skim.relative_to(root)
            top_dir = rel.parts[0] if len(rel.parts) > 1 else ""
            matches = authors.get(norm(top_dir), [])

            if label == "Recherche":
                status = "RECHERCHE_SAS"
                target = "Sauvegardes_textes_recherche/Skims_Mac"
            elif len(matches) == 1:
                status = "OK_UNIQUE"
                target = f"{matches[0]}/Skims_Mac"
            elif len(matches) > 1:
                status = "AMBIGU"
                target = f"_Skims_Ambigus/{label}"
            else:
                status = "NON_TROUVE"
                target = f"_Skims_Non_Trouves/{label}"

            counts[status] = counts.get(status, 0) + 1
            plan_lines.append(f"{status}\t{label}\t{top_dir}\t{skim}\t{target}")
            if status == "OK_UNIQUE":
                by_target.setdefault(target, []).append(skim)

    out_plan = Path.home() / "skim_plan_fast.tsv"
    out_plan.write_text("\n".join(plan_lines) + "\n", encoding="utf-8")

    stage = Path.home() / "Skims_Stage_Unique"
    for target, skims in by_target.items():
        dest_dir = stage / target
        dest_dir.mkdir(parents=True, exist_ok=True)
        for s in skims:
            link = dest_dir / s.name
            if not link.exists():
                try:
                    link.hardlink_to(s)
                except OSError:
                    link.symlink_to(s)

    print("Répartition :", counts)
    print(f"Plan : {out_plan}")
    print(f"Staging prêt : {stage}")


if __name__ == "__main__":
    main()