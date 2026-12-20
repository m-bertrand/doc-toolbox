from __future__ import annotations

import csv
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unicodedata

DEFAULT_ALIASES: dict[str, tuple[str, str]] = {
    # (domain, exact_folder_in_1_auteurs)
    "aristote": ("Philosophie", "ARISTOTE"),
    "platon": ("Philosophie", "PLATON"),
    "hegel": ("Philosophie", "HEGEL"),
    "cournot": ("Philosophie", "COURNOT"),
    "kant": ("Philosophie", "Kant"),
    "locke": ("Philosophie", "Locke"),
    "marx": ("Philosophie", "Marx"),
    "leibniz": ("Philosophie", "Leibniz"),
    "bergson": ("Philosophie", "Bergson"),
    "simondon": ("Philosophie", "Simondon"),
    "brunschvicg": ("Philosophie", "Brunschvicg"),
    "fontenelle": ("Philosophie", "Fontenelle"),
    "renouvier": ("Philosophie", "Renouvier"),
    "gassendi": ("Philosophie", "Gassendi"),
    "boutroux": ("Philosophie", "Boutroux"),
    "cavailles": ("Philosophie", "Cavaillès (et Lautman)"),
    "bourdieu": ("SES", "BOURDIEU"),
    "comte": ("SES", "Comte"),
    "durkheim": ("SES", "DURKHEIM"),
    "halbwachs": ("SES", "Halbwachs"),
    "simmel": ("SES", "Simmel"),
    "tarde": ("SES", "Tarde"),
    "mauss": ("SES", "Mauss"),
    "boudon": ("SES", "Boudon"),
    "brian": ("SES", "Brian"),
    "espinas": ("SES", "Espinas"),
    "strauss": ("SES", "Strauss"),
}

# Routage de repli pour dossiers non-auteurs (époques, courants, concours)
NON_AUTHOR_ROUTES: dict[tuple[str, str], str] = {
    ("Philosophie", "ecole de francfort"): "Philosophie/2. Courants et périodes/Annotations",
    ("Philosophie", "vorovka et tchecoslovaquie"): "Philosophie/2. Courants et périodes/Annotations",
    ("Philosophie", "hellenisme et monde latin jusque augustin"): "Philosophie/2. Courants et périodes/Hellénisme et monde latin jusque Augustin/Annotations",
    ("Philosophie", "la morale"): "Agrég 2027/La morale/Annotations",
    ("Philosophie", "la vie"): "Philosophie/6. Travail perso/Annotations",
    ("Philosophie", "philog"): "Philosophie/6. Travail perso/Annotations",
    ("Philosophie", "oraux capes"): "Philosophie/6. Travail perso/Annotations",
    ("Philosophie", "metaphysique - oral agregation 2026"): "Philosophie/6. Travail perso/Annotations",
    ("Philosophie", "protocole oral de fer"): "Philosophie/6. Travail perso/Annotations",
    ("Philosophie", "rapport & copies"): "Philosophie/6. Travail perso/Annotations",
    ("SES", "oberschall 1990"): "SES/3. Cours_Ressources_Perso/Annotations",
}


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFC", text))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[^\w\s-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def load_drive_buckets(tree_file: Path) -> dict[str, dict[str, dict[str, str]]]:
    """Extrait depuis arbre-drive.tex les dossiers de 1. Auteurs, 2. Courants..., 3. Cours..."""
    buckets: dict[str, dict[str, dict[str, str]]] = {
        "Philosophie": {"authors": {}, "currents": {}, "courses": {}},
        "SES": {"authors": {}, "currents": {}, "courses": {}},
    }
    patterns = [
        ("Philosophie", "authors", "Philosophie/1. Auteurs/"),
        ("Philosophie", "currents", "Philosophie/2. Courants et périodes/"),
        ("Philosophie", "courses", "Philosophie/6. Travail perso/"),
        ("SES", "authors", "SES/1. Auteurs/"),
        ("SES", "currents", "SES/2. Concepts, Courants, Méthodes/"),
        ("SES", "courses", "SES/3. Cours_Ressources_Perso/"),
    ]
    for raw_line in tree_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = unicodedata.normalize("NFC", raw_line.strip().rstrip("/"))
        for domain, bucket, prefix in patterns:
            if line.startswith(prefix):
                rel = line[len(prefix):]
                if rel and "/" not in rel:
                    buckets[domain][bucket][norm(rel)] = line
    return buckets


def _resolve_rclone() -> str | None:
    found = shutil.which("rclone")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/rclone", "/usr/local/bin/rclone"):
        if Path(candidate).exists():
            return candidate
    return None


def build_plan(
    philo_src: Path,
    ses_src: Path,
    tree_file: Path,
    out_dir: Path,
    log,
) -> tuple[Path, Path, Path]:
    buckets = load_drive_buckets(tree_file)
    rows: list[dict[str, str]] = []

    for domain, src in (("Philosophie", philo_src), ("SES", ses_src)):
        if not src.exists():
            log(f"Attention : dossier introuvable ({src})")
            continue

        authors = buckets[domain]["authors"]
        for skim in sorted(src.rglob("*.skim")):
            rel_parts = skim.relative_to(src).parts
            top_folder = rel_parts[0] if len(rel_parts) > 1 else "_RACINE"
            top_norm = norm(top_folder)

            status = "AMBIGU"
            target_dir = f"_A_CLASSER_SKIM/{domain}/{top_folder}"
            reason = "aucune correspondance"
            approved = "0"

            if top_folder == "_RACINE":
                status = "A_CLASSER"
                reason = "fichier à la racine"
            elif top_norm in authors:
                status = "AUTO"
                target_dir = f"{authors[top_norm]}/Annotations"
                reason = "match exact 1. Auteurs"
                approved = "1"
            elif top_norm in DEFAULT_ALIASES:
                alias_domain, alias_folder = DEFAULT_ALIASES[top_norm]
                alias_key = norm(alias_folder)
                if alias_domain == domain and alias_key in buckets[domain]["authors"]:
                    status = "AUTO"
                    target_dir = f"{buckets[domain]['authors'][alias_key]}/Annotations"
                    reason = "alias validé"
                    approved = "1"
                elif alias_domain != domain:
                    status = "AMBIGU"
                    reason = f"auteur présent dans {alias_domain}, pas dans {domain}"
            elif (domain, top_norm) in NON_AUTHOR_ROUTES:
                status = "ROUTE_AUTRE"
                target_dir = NON_AUTHOR_ROUTES[(domain, top_norm)]
                reason = "courant/thème/concours"

            rows.append({
                "approved": approved,
                "status": status,
                "domain": domain,
                "top_folder": top_folder,
                "filename": skim.name,
                "src": str(skim),
                "dst_dir": target_dir,
                "dst": f"{target_dir}/{skim.name}",
                "reason": reason,
            })

    out_dir.mkdir(parents=True, exist_ok=True)
    plan_csv = out_dir / "sort_skims_plan.csv"
    llm_json = out_dir / "skims_for_llm.json"
    report_md = out_dir / "sort_skims_report.md"

    fieldnames = [
        "approved", "status", "domain", "top_folder",
        "filename", "src", "dst_dir", "dst", "reason",
    ]
    with plan_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    unresolved = [r for r in rows if r["status"] != "AUTO"]
    llm_payload = {
        "drive_targets": {
            domain: {
                k: sorted(v.values()) for k, v in data.items()
            }
            for domain, data in buckets.items()
        },
        "unresolved_skims": [
            {
                "domain": r["domain"],
                "top_folder": r["top_folder"],
                "filename": r["filename"],
                "status": r["status"],
                "reason": r["reason"],
                "current_dst_dir": r["dst_dir"],
            }
            for r in unresolved
        ],
    }
    llm_json.write_text(json.dumps(llm_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    lines = [
        "# Rapport de routage des .skim",
        f"- Total `.skim` : {len(rows)}",
        *[f"- {k} : {v}" for k, v in sorted(counts.items())],
        "",
        "## Prochaines étapes",
        "1. Relire `sort_skims_plan.csv` (passer `approved` à `1` pour les lignes à copier).",
        "2. Optionnel : envoyer `skims_for_llm.json` à un LLM pour proposer `dst_dir` sur les lignes non-AUTO.",
        "3. Lancer l'exécution en `dry_run=True` puis `dry_run=False`.",
    ]
    report_md.write_text("\n".join(lines), encoding="utf-8")

    log(f"Plan généré : {plan_csv} ({len(rows)} .skim, {len(unresolved)} non-AUTO)")
    log(f"Paquet LLM : {llm_json}")
    log(f"Rapport : {report_md}")
    return plan_csv, llm_json, report_md


def apply_plan(plan_csv: Path, remote: str, dry_run: bool, log) -> None:
    rclone_bin = _resolve_rclone()
    if not rclone_bin:
        raise RuntimeError("rclone est introuvable.")
    if not remote.endswith(":"):
        remote = f"{remote}:"

    with plan_csv.open("r", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("approved", "").strip() == "1"]

    if not rows:
        log("Aucune ligne avec approved=1 dans le CSV.")
        return

    # Regroupement par dossier cible Drive pour limiter les appels rclone
    grouped: dict[str, list[Path]] = {}
    for r in rows:
        grouped.setdefault(r["dst_dir"].strip("/"), []).append(Path(r["src"]))

    mode_flag = ["--dry-run"] if dry_run else []
    for dst_dir, srcs in grouped.items():
        with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as tf:
            names_seen: dict[str, int] = {}
            stage = Path(tempfile.mkdtemp(prefix="skim_route_"))
            try:
                for s in srcs:
                    if not s.exists():
                        log(f"  Absent : {s}")
                        continue
                    fname = s.name
                    key = fname.lower()
                    if key in names_seen:
                        names_seen[key] += 1
                        fname = f"{s.stem}__{names_seen[key]}{s.suffix}"
                    else:
                        names_seen[key] = 0
                    shutil.copy2(s, stage / fname)
                    tf.write(f"{fname}\n")
                tf.flush()

                dst = f"{remote}{dst_dir}"
                cmd = [
                    rclone_bin, "copy", str(stage), dst,
                    "--files-from", tf.name,
                    "--update", "--tpslimit", "8", "--retries", "3",
                    "--log-level", "INFO", *mode_flag,
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
                if proc.returncode != 0:
                    log(f"  Erreur -> {dst} : {proc.stderr.strip()}")
                else:
                    log(f"  OK ({len(srcs)} fichier(s)) -> {dst}")
            finally:
                Path(tf.name).unlink(missing_ok=True)
                shutil.rmtree(stage, ignore_errors=True)


def run(file_paths: list[str], options: dict, log) -> str:
    action = (options.get("action") or "plan").strip()
    philo_src = Path(options.get("philo_src", "/Users/mathisbertrand/Downloads/Philosophie")).expanduser()
    ses_src = Path(options.get("ses_src", "/Users/mathisbertrand/Downloads/SES")).expanduser()
    tree_file = Path(options.get("tree_file", "/Users/mathisbertrand/doc-toolbox/arbre-drive.tex")).expanduser()
    out_dir = Path(options.get("out_dir", "/Users/mathisbertrand/Downloads/skim_routing")).expanduser()
    remote = (options.get("remote") or "gdrive:").strip()
    dry_run = bool(options.get("dry_run", True))

    plan_csv, _, _ = build_plan(philo_src, ses_src, tree_file, out_dir, log)
    if action == "apply":
        apply_plan(plan_csv, remote=remote, dry_run=dry_run, log=log)
    return str(out_dir)