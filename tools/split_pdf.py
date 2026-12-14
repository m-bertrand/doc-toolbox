import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable


def find_qpdf() -> str:
    candidates = [
        shutil.which("qpdf"),
        "/opt/homebrew/bin/qpdf",
        "/usr/local/bin/qpdf",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    raise FileNotFoundError(
        "qpdf est introuvable. Installe-le avec : brew install qpdf"
    )


def run(file_path: str, options: dict, log: Callable[[str], None]) -> Path:
    path = Path(file_path).resolve()
    if path.suffix.lower() != ".pdf":
        log(f"Ignoré (pas un PDF) : {path.name}")
        return path.parent

    step = int(options.get("pages_per_chunk", 100))
    qpdf_bin = find_qpdf()

    total_str = subprocess.check_output(
        [qpdf_bin, "--show-npages", str(path)], text=True
    ).strip()
    total = int(total_str)

    if total <= step:
        log(f"{path.name} : {total} pages (inférieur ou égal à {step}), aucune découpe nécessaire.")
        return path.parent

    n = (total + step - 1) // step
    balanced_step = (total + n - 1) // n
    log(f"{path.name} ({total} pages) -> {n} blocs équilibrés (~{balanced_step} pages/bloc)")

    for i in range(1, n + 1):
        start = (i - 1) * balanced_step + 1
        end = min(i * balanced_step, total)
        out = path.with_name(f"{path.stem}_part{i:02d}_p{start}-{end}.pdf")
        subprocess.run(
            [qpdf_bin, str(path), "--pages", ".", f"{start}-{end}", "--", str(out)],
            check=True,
        )
        log(f"  Créé : {out.name}")

    return path.parent
