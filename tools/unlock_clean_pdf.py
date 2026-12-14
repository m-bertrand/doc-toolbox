import os
import subprocess
from pathlib import Path
from typing import Callable
import pymupdf as fitz

from .split_pdf import find_qpdf


def run(file_path: str, options: dict, log: Callable[[str], None]) -> Path:
    path = Path(file_path).resolve()
    if path.suffix.lower() != ".pdf":
        log(f"Ignoré (pas un PDF) : {path.name}")
        return path.parent

    password = (options.get("password") or "").strip()
    clear_metadata = bool(options.get("clear_metadata", True))
    optimize = bool(options.get("optimize", True))

    qpdf_bin = find_qpdf()
    out_path = path.with_name(f"{path.stem}_propre.pdf")
    tmp_path = path.with_name(f"{path.stem}_decrypt_tmp.pdf")

    cmd = [qpdf_bin, "--decrypt"]
    if password:
        cmd.append(f"--password={password}")
    cmd.extend([str(path), str(tmp_path)])

    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
        # qpdf renvoie 0 (succès) ou 3 (succès avec avertissements mineurs)
        if res.returncode not in (0, 3):
            err = res.stderr.strip() or res.stdout.strip()
            raise RuntimeError(f"Échec qpdf : {err}")

        if clear_metadata or optimize:
            with fitz.open(str(tmp_path)) as doc:
                if clear_metadata:
                    doc.set_metadata({})
                    try:
                        doc.del_xml_metadata()
                    except Exception:
                        pass
                doc.save(
                    str(out_path),
                    garbage=4 if optimize else 0,
                    deflate=optimize,
                    clean=optimize,
                )
        else:
            os.replace(tmp_path, out_path)
    finally:
        if tmp_path.exists():
            os.remove(tmp_path)

    actions = ["déverrouillé"]
    if clear_metadata:
        actions.append("métadonnées effacées")
    if optimize:
        actions.append("structure nettoyée")
    log(f"{path.name} -> {out_path.name} ({', '.join(actions)})")
    return path.parent
