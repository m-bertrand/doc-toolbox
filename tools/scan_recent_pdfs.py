from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re
import shutil
import subprocess

WATCH_FOLDERS: list[tuple[str, str, Path]] = [
    ("scan_philo", "Philosophie", Path("/Users/mathisbertrand/Downloads/Philosophie")),
    ("scan_ses", "SES", Path("/Users/mathisbertrand/Downloads/SES")),
    ("scan_recherche", "Recherche", Path("/Users/mathisbertrand/Downloads/Recherche")),
]

TARGET_EXTENSIONS: set[str] = {".pdf", ".skim"}

STATE_FILE = Path.home() / ".doc_toolbox_pdf_scan.json"
DOWNLOADS_DIR = Path.home() / "Downloads"

DATE_MODE_ADDED = "Date d'ajout (Finder / macOS)"
DATE_MODE_MODIFIED = "Date de modification"
DATE_MODE_CREATED = "Date de création"


def _local_tz():
    return datetime.now().astimezone().tzinfo


def get_default_since_date() -> str:
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            saved = data.get("last_sync_date")
            if isinstance(saved, str) and saved.strip():
                return saved.strip()
        except Exception:
            pass
    return (date.today() - timedelta(days=7)).strftime("%d/%m/%Y")


def get_default_staging_name() -> str:
    return f"PDFs_a_envoyer_Drive_{date.today().strftime('%Y-%m-%d')}"


def _save_sync_date(dt: date) -> None:
    payload = {"last_sync_date": dt.strftime("%d/%m/%Y")}
    STATE_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _parse_since_date(raw: str) -> datetime:
    text = raw.strip()
    if not text:
        text = get_default_since_date()

    tz = _local_tz()

    rel_match = re.fullmatch(r"(\d+)\s*[jd]?", text.lower())
    if rel_match:
        days = int(rel_match.group(1))
        target = date.today() - timedelta(days=days)
        return datetime(target.year, target.month, target.day, tzinfo=tz)

    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=tz)
        except ValueError:
            continue

    raise ValueError(
        f"Format de date non reconnu : '{raw}'. "
        "Utilise JJ/MM/AAAA (ex. 01/12/2026), AAAA-MM-JJ ou un nombre de jours (ex. 7j)."
    )


def _format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} o"
    kb = size_bytes / 1024
    if kb < 1024:
        return f"{kb:.0f} Ko"
    mb = kb / 1024
    if mb < 1024:
        return f"{mb:.1f} Mo".replace(".", ",")
    gb = mb / 1024
    return f"{gb:.2f} Go".replace(".", ",")


def _get_macos_date_added_map(paths: list[Path]) -> dict[Path, datetime]:
    tz = _local_tz()
    results: dict[Path, datetime] = {}
    chunk_size = 100

    for i in range(0, len(paths), chunk_size):
        batch = paths[i : i + chunk_size]
        cmd = ["/usr/bin/mdls", "-raw", "-name", "kMDItemDateAdded", *[str(p) for p in batch]]
        try:
            proc = subprocess.run(
                cmd, capture_output=True, encoding="utf-8", errors="replace", check=False
            )
        except OSError:
            return results

        if proc.returncode != 0 or not proc.stdout:
            continue

        raw_out = proc.stdout[:-1] if proc.stdout.endswith("\x00") else proc.stdout
        values = raw_out.split("\x00")
        if len(values) != len(batch):
            continue

        for path, val in zip(batch, values):
            val = val.strip()
            if not val or val == "(null)":
                continue
            try:
                dt = datetime.strptime(val, "%Y-%m-%d %H:%M:%S %z").astimezone(tz)
                results[path] = dt
            except ValueError:
                continue

    return results


def _get_file_date(path: Path, date_mode: str, added_map: dict[Path, datetime]) -> tuple[datetime, str]:
    tz = _local_tz()
    stat = path.stat()
    mtime = datetime.fromtimestamp(stat.st_mtime, tz=tz)
    birthtime = datetime.fromtimestamp(getattr(stat, "st_birthtime", stat.st_mtime), tz=tz)

    if date_mode == DATE_MODE_MODIFIED:
        return mtime, "modif."
    if date_mode == DATE_MODE_CREATED:
        return birthtime, "création"

    if path in added_map:
        return added_map[path], "ajout"
    return max(mtime, birthtime), "repli modif./création"


def _collect_files(root: Path, extensions: set[str] = TARGET_EXTENSIONS) -> list[Path]:
    files: list[Path] = []
    allowed = {ext.lower() for ext in extensions}
    for p in root.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in allowed:
            continue
        rel_parts = p.relative_to(root).parts
        if any(part.startswith(".") for part in rel_parts):
            continue
        files.append(p)
    return files


def _sanitize_folder_name(name: str) -> str:
    cleaned = name.strip().replace("/", "_").replace(":", "_")
    if not cleaned or cleaned in (".", ".."):
        return get_default_staging_name()
    return cleaned


def run(file_paths: list[str], options: dict, log) -> str:
    since_dt = _parse_since_date(options.get("since_date", ""))
    date_mode = options.get("date_mode", DATE_MODE_ADDED)
    copy_to_folder = options.get("copy_to_folder", True)
    staging_name = _sanitize_folder_name(options.get("staging_name", get_default_staging_name()))
    export_md = options.get("export_md", True)
    save_marker = options.get("save_marker", False)

    raw_exts = options.get("extensions")
    extensions = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in raw_exts} if raw_exts else TARGET_EXTENSIONS

    selected_folders = [
        (label, folder)
        for key, label, folder in WATCH_FOLDERS
        if options.get(key, True)
    ]

    if not selected_folders:
        log("Aucun dossier sélectionné.")
        return ""

    log(f"Critère : {date_mode} | Depuis le {since_dt.strftime('%d/%m/%Y')}")

    all_findings: dict[str, dict[str, list[dict]]] = {}
    total_count = 0
    ext_counts: defaultdict[str, int] = defaultdict(int)

    for label, root in selected_folders:
        if not root.exists():
            log(f"Attention : dossier introuvable ({root})")
            continue

        files = _collect_files(root, extensions)
        added_map = _get_macos_date_added_map(files) if date_mode == DATE_MODE_ADDED and files else {}

        grouped: dict[str, list[dict]] = defaultdict(list)
        folder_count = 0

        for file_path in files:
            try:
                file_dt, source_tag = _get_file_date(file_path, date_mode, added_map)
                size_bytes = file_path.stat().st_size
            except OSError:
                continue

            if file_dt >= since_dt:
                rel_path = file_path.relative_to(root)
                rel_parent = file_path.parent.relative_to(root)
                subfolder = "(racine)" if str(rel_parent) == "." else str(rel_parent)
                ext = file_path.suffix.lower()
                grouped[subfolder].append(
                    {
                        "name": file_path.name,
                        "path": file_path,
                        "rel_path": rel_path,
                        "ext": ext,
                        "date": file_dt,
                        "source": source_tag,
                        "size": _format_size(size_bytes),
                    }
                )
                folder_count += 1
                total_count += 1
                ext_counts[ext] += 1

        all_findings[label] = grouped
        log(f"\n=== {label} ({folder_count} fichier(s) trouvé(s) sur {len(files)} scannés) ===")

        if not grouped:
            log("  Aucun nouveau fichier.")
            continue

        for subfolder in sorted(grouped.keys()):
            log(f"  [{subfolder}]")
            items = sorted(grouped[subfolder], key=lambda x: (x["date"], x["name"]), reverse=True)
            for item in items:
                d_str = item["date"].strftime("%d/%m/%Y %H:%M")
                log(f"    • {d_str} — {item['name']} ({item['size']})")

    summary_parts = [f"{ext_counts[e]} {e}" for e in sorted(ext_counts.keys()) if ext_counts[e] > 0]
    summary_suffix = f" ({', '.join(summary_parts)})" if summary_parts else ""
    log(f"\nTotal : {total_count} fichier(s) trouvé(s){summary_suffix}.")

    output_folder = ""
    staging_dir: Path | None = None

    if copy_to_folder:
        if total_count == 0:
            log("Aucun fichier à copier : aucun dossier créé.")
        else:
            staging_dir = DOWNLOADS_DIR / staging_name
            copied = 0
            for label, grouped in all_findings.items():
                for items in grouped.values():
                    for item in items:
                        dest = staging_dir / label / item["rel_path"]
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(item["path"], dest)
                        copied += 1
            log(f"{copied} fichier(s) copié(s) dans : {staging_dir}")
            output_folder = str(staging_dir)

    if export_md:
        if staging_dir is not None:
            report_path = staging_dir / "00_liste_fichiers.md"
        else:
            today_str = date.today().strftime("%Y-%m-%d")
            report_path = DOWNLOADS_DIR / f"fichiers_a_envoyer_drive_{today_str}.md"
            output_folder = str(DOWNLOADS_DIR)

        lines = [
            f"# Nouveaux fichiers (PDF / Skim) depuis le {since_dt.strftime('%d/%m/%Y')}",
            "",
            f"- **Scan effectué le** : {datetime.now().strftime('%d/%m/%Y à %H:%M')}",
            f"- **Critère de date** : {date_mode}",
            f"- **Total trouvé** : {total_count} fichier(s){summary_suffix}",
            "",
        ]

        for label, grouped in all_findings.items():
            count = sum(len(v) for v in grouped.values())
            lines.append(f"## {label} ({count})")
            lines.append("")
            if not grouped:
                lines.append("_Aucun nouveau fichier._")
                lines.append("")
                continue

            for subfolder in sorted(grouped.keys()):
                lines.append(f"### {subfolder}")
                lines.append("")
                items = sorted(grouped[subfolder], key=lambda x: (x["date"], x["name"]), reverse=True)
                for item in items:
                    d_str = item["date"].strftime("%d/%m/%Y")
                    lines.append(
                        f"- [ ] **{item['name']}** — {d_str} ({item['size']}) · `{item['rel_path']}`"
                    )
                lines.append("")

        report_path.write_text("\n".join(lines), encoding="utf-8")
        log(f"Check-list Markdown enregistrée : {report_path}")

    if save_marker:
        _save_sync_date(date.today())
        log(f"Repère mis à jour au {date.today().strftime('%d/%m/%Y')} pour le prochain lancement.")

    return output_folder