import plistlib
import subprocess
from pathlib import Path
from typing import Callable


APPLESCRIPT_GET_SKIM_DOCS = r'''
if application "Skim" is running then
    tell application "Skim"
        repeat with doc in documents
            if modified of doc then
                save doc
            end if
        end repeat
        set pdfFiles to the file of every document
        set outPaths to {}
        repeat with pdfFile in pdfFiles
            if pdfFile is not missing value then
                set end of outPaths to (POSIX path of pdfFile)
            end if
        end repeat
        set AppleScript's text item delimiters to linefeed
        return outPaths as text
    end tell
else
    return "__SKIM_NOT_RUNNING__"
end if
'''


def create_rtf_header() -> str:
    return (
        "{\\rtf1\\ansi\\ansicpg1252\\uc1\n"
        "{\\fonttbl"
        "{\\f0\\froman\\fcharset0\\fprq2 Times New Roman;}"
        "{\\f1\\fnil\\fcharset2\\fprq2 Symbol;}"
        "{\\f2\\fnil\\fcharset0\\fprq2 Arial Unicode MS;}"
        "}\n"
        "{\\colortbl;\\red255\\green255\\blue255;}\n"
        "\\f0\\fs28\n"
        "\\margl1440\\margr1440\\paperw11900\\paperh16840\n"
    )


def format_rtf_text(text: str | None) -> str:
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    out: list[str] = []
    for ch in text:
        if ch == "\\":
            out.append("\\\\")
        elif ch == "{":
            out.append("\\{")
        elif ch == "}":
            out.append("\\}")
        elif ch == "\n":
            out.append("\\line\n")
        elif ord(ch) < 128:
            out.append(ch)
        else:
            code = ord(ch)
            if code > 32767:
                code -= 65536
            out.append(f"\\u{code}?")
    return "".join(out)


def read_skim_annotations(skim_path: Path) -> list[tuple[int, str]]:
    with open(skim_path, "rb") as f:
        plist_data = plistlib.load(f)

    annotations: list[tuple[int, str]] = []
    if isinstance(plist_data, list):
        for item in plist_data:
            if not isinstance(item, dict):
                continue
            page = item.get("pageIndex")
            raw_contents = item.get("contents")
            contents = raw_contents.strip() if isinstance(raw_contents, str) else ""
            if page is not None and contents:
                annotations.append((int(page), contents))

    annotations.sort(key=lambda x: x[0])
    return annotations


def write_rtf(annotations: list[tuple[int, str]], out_path: Path) -> None:
    chunks = [create_rtf_header()]
    for page, contents in annotations:
        chunks.append("\\par\\par\n")
        chunks.append(f"{{\\b Page {page + 1}:}}\\par\n")
        chunks.append("\\li720 ")
        chunks.append(format_rtf_text(contents))
        chunks.append("\\li0\\par\n")
    chunks.append("}")
    out_path.write_text("".join(chunks), encoding="utf-8")


def write_markdown(annotations: list[tuple[int, str]], title: str, out_path: Path) -> None:
    lines = [f"# {title} — annotations", ""]
    for page, contents in annotations:
        lines.append(f"## Page {page + 1}")
        lines.append("")
        lines.append(contents)
        lines.append("")
    out_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def get_open_skim_pdfs() -> list[Path]:
    res = subprocess.run(
        ["/usr/bin/osascript", "-e", APPLESCRIPT_GET_SKIM_DOCS],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        err = res.stderr.strip() or "Erreur AppleScript inconnue."
        raise RuntimeError(
            f"Impossible de communiquer avec Skim ({err}). "
            "Vérifie Réglages Système > Confidentialité et sécurité > Automatisation."
        )

    output = res.stdout.strip()
    if output == "__SKIM_NOT_RUNNING__":
        raise RuntimeError("Skim n'est pas ouvert.")
    if not output:
        return []
    return [Path(line).resolve() for line in output.splitlines() if line.strip()]


def resolve_skim_file(path: Path) -> Path:
    if path.suffix.lower() == ".skim":
        return path
    return path.with_suffix(".skim")


def run(file_paths: list[str], options: dict, log: Callable[[str], None]) -> Path | str:
    source = options.get("source", "Documents ouverts dans Skim (sauvegarde auto)")
    out_format = options.get("output_format", "RTF (format actuel)")

    if source.startswith("Documents ouverts"):
        targets = get_open_skim_pdfs()
        if not targets:
            log("Aucun document enregistré n'est ouvert dans Skim.")
            return ""
        log(f"{len(targets)} document(s) ouvert(s) dans Skim (modifications sauvegardées).")
    else:
        if not file_paths:
            log("Ajoute au moins un fichier .skim ou .pdf dans la liste.")
            return ""
        targets = [Path(p).resolve() for p in file_paths]

    last_folder: Path | str = ""
    for target in targets:
        skim_path = resolve_skim_file(target)
        if not skim_path.exists():
            log(f"Fichier .skim introuvable pour : {target.name}")
            continue

        annotations = read_skim_annotations(skim_path)
        if not annotations:
            log(f"Aucune annotation trouvée dans : {skim_path.name}")
            continue

        created: list[str] = []
        if out_format in ("RTF (format actuel)", "RTF + Markdown"):
            rtf_path = skim_path.with_name(f"{skim_path.stem}_annotations.rtf")
            write_rtf(annotations, rtf_path)
            created.append(rtf_path.name)

        if out_format in ("Markdown (.md)", "RTF + Markdown"):
            md_path = skim_path.with_name(f"{skim_path.stem}_annotations.md")
            write_markdown(annotations, skim_path.stem, md_path)
            created.append(md_path.name)

        log(f"{skim_path.name} ({len(annotations)} annotations) -> {', '.join(created)}")
        last_folder = skim_path.parent

    return last_folder
