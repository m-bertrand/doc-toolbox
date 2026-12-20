# doc-toolbox

[English](#english) · [Français](#français)

---

## English

A local, modular macOS desktop utility built with **Python** and **PySide6** to centralize everyday PDF, RTF, Skim, Markdown, LaTeX, and Google Drive staging workflows through a single drag-and-drop interface.

Everything runs offline on your machine. Adding a new tool requires only a Python module in `tools/` and one entry in `tools/__init__.py`—no app recompilation needed.

### Included tools

| Tool | Engine | What it does |
| :--- | :--- | :--- |
| **Split PDF** | `qpdf` | Splits large PDFs into evenly sized chunks (default: 100 pages max per file) for AI upload or reading. |
| **Merge PDFs** | `PyMuPDF` | Merges PDFs in the exact list order (drag-and-drop reorderable) with optional table-of-contents bookmarks. |
| **Extract / remove pages** | `PyMuPDF` | Keeps or deletes custom page ranges (e.g., `1-12, 45, 78-fin`). |
| **Split double-page spreads** | `PyMuPDF` | Splits scanned two-page spreads vectorially (preserving OCR/text layers) with optional border trimming and cover exclusions. |
| **Unlock / clean PDF** | `qpdf` + `PyMuPDF` | Removes copy/print restrictions, strips metadata (including XMP), and cleans/compresses internal streams. |
| **Skim annotations** | `osascript` + `plistlib` | Auto-saves open PDFs in Skim and exports sorted `.skim` annotations to RTF and/or Markdown (also supports dropped `.skim`/`.pdf` files). |
| **Convert to Markdown** | `PyMuPDF` + `textutil` | Converts PDF and RTF files to Markdown while preserving bold, italic, underline, and CSS colors. |
| **Compile LaTeX** | LuaLaTeX / Biber / `makeindex` | Compiles `.tex` documents (with optional `force_bib`, `clean_aux`, and remote `rclone` backup), plus a **QuickLaTeX** button in the UI (skips bibliography/index passes for fast iteration). |
| **Recent PDFs (Drive)** | `mdls` + `shutil` | Scans configured download folders for recent PDFs, copies them into a dated staging folder with a Markdown checklist, and remembers the last sync date (`~/.doc_toolbox_pdf_scan.json`). |
| **Critical vault (Drive)** | `rclone` | Incremental `copy --update` backup (no deletion) of `.skim`, notes, drafts, and `.tex`/`.md` sources with dated logs; optional unless using Drive backup. |

### Requirements

- **macOS** (uses native `textutil`, `osascript`, `mdls`, `sips`, and `iconutil`)
- **Python 3.12 or 3.13** (`brew install python@3.12` recommended for prebuilt binary wheels)
- **qpdf** (`brew install qpdf`)
- **TeX / LuaLaTeX distribution** *(optional, only required for the LaTeX compilation tool; `compile_latex.py` automatically prepends `/Library/TeX/texbin`, `/opt/homebrew/bin`, and `/usr/local/bin` to `PATH` when available)*
- **Skim** *(optional, only required for the Skim annotations module)*
- **rclone** *(optional, only required if remote Google Drive backup is enabled in LaTeX options)*

### Installation

```bash
git clone https://github.com/m-bertrand/doc-toolbox.git
cd doc-toolbox
./install_app.sh
```

To install the launcher under a custom macOS application name:

```bash
./install_app.sh "MyToolbox"
```

The script creates a local `.venv`, installs dependencies from `requirements.txt`, builds `AppIcon.icns` if a square `icon.png` is placed at the repository root, and creates the `.app` launcher in `/Applications`.

You can also run the app directly without creating a launcher:

```bash
.venv/bin/python app.py
```

### UI notes

- **Busy locking & feedback:** During background execution (`WorkerThread`), tool selection, file list editing, drag-and-drop, and option controls are locked; logs display per-file/batch status and a final `OK / error(s)` summary.
- **Output folder reset:** Switching tools resets the last output folder and disables *Open folder* until a new run finishes with an output path.
- **Extension warnings:** Dropping or running files outside a tool's declared extensions logs a warning without blocking execution.
- **QuickLaTeX action:** Shown for the LaTeX compiler tool to run a fast single-pass `lualatex` build (`quick_mode=True`, `no_bib=True`, `no_idx=True`).

### Project structure

```text
doc-toolbox/
├── app.py                     # Interface graphique PySide6
├── install_app.sh             # Script d'installation et création du lanceur .app
├── requirements.txt           # Dépendances Python
├── icon.png                   # Icône personnalisée optionnelle (PNG carré)
└── tools/
    ├── __init__.py            # Registre central des outils et de leurs options
    ├── split_pdf.py
    ├── merge_pdf.py
    ├── extract_pages.py
    ├── split_spreads.py
    ├── unlock_clean_pdf.py
    ├── skim_annotations.py
    ├── doc_to_md.py
    ├── compile_latex.py
    ├── compile_latex.py
    ├── scan_recent_pdfs.py
    └── backup_critical_rclone.py
```
### Extending the toolbox

1. Create `tools/my_tool.py` exposing `run(file_path, options, log)` (or `run(file_paths, options, log)` for `batch` mode).
2. Import it and declare its metadata and UI options (`int`, `bool`, `str`, `choice`) inside `TOOLS` in `tools/__init__.py`.
3. Relaunch the app—the new tool appears automatically.

### Troubleshooting

* **Skim automation prompt:** on first run of *Annotations Skim*, allow macOS Automation access (*System Settings → Privacy & Security → Automation*).
* **App icon on a fresh clone:** `AppIcon.icns` is ignored by `.gitignore`; place a square `icon.png` at the repo root before running `./install_app.sh`.
* **Launch errors:** check `error.log` at the root of the repository.

---

## Français

Une boîte à outils locale et modulaire pour **macOS** (Python + PySide6) qui centralise les traitements courants de fichiers PDF, RTF, Skim, Markdown, LaTeX et la préparation d'envois Google Drive dans une interface unique à glisser-déposer.

Tout s'exécute hors ligne sur votre machine. Ajouter un outil consiste à déposer un fichier Python dans `tools/` et à le déclarer dans `tools/__init__.py`, sans jamais recompiler d'application.

### Outils inclus

| Outil | Moteur | Fonction |
| --- | --- | --- |
| **Découper un PDF** | `qpdf` | Divise un PDF volumineux en blocs équilibrés (100 pages max par défaut), prêts à être envoyés à une IA. |
| **Fusionner des PDF** | `PyMuPDF` | Assemble les fichiers dans l'ordre exact de la liste (réordonnable à la souris) avec création optionnelle de signets dans le sommaire. |
| **Extraire / supprimer des pages** | `PyMuPDF` | Isole ou retire des plages de pages libres (ex. `1-12, 45, 78-fin`). |
| **Scinder doubles pages** | `PyMuPDF` | Coupe en deux les planches numérisées en double page (en vectoriel, sans perdre la couche texte/OCR), avec rognage des marges et gestion des couvertures. |
| **Déverrouiller / nettoyer PDF** | `qpdf` + `PyMuPDF` | Supprime les restrictions (copie/impression), efface les métadonnées (y compris XMP) et assainit la structure du fichier. |
| **Annotations Skim** | `osascript` + `plistlib` | Sauvegarde automatiquement les PDF ouverts dans Skim et exporte leurs annotations `.skim` triées par page en RTF et/ou Markdown (fonctionne aussi sur des fichiers déposés). |
| **Convertir en Markdown** | `PyMuPDF` + `textutil` | Convertit les fichiers PDF et RTF en Markdown en préservant le gras, l'italique, le soulignement et les couleurs CSS. |
| **Compiler LaTeX** | LuaLaTeX / Biber / `makeindex` | Compile les fichiers `.tex` (avec options `force_bib`, `clean_aux` et sauvegarde distante `rclone`), avec un bouton **QuickLaTeX** dans l'interface (sans passes biblio/index pour les itérations rapides). |
| **Nouveaux PDF (Drive)** | `mdls` + `shutil` | Scanne les dossiers de téléchargement configurés, copie les PDF récents dans un dossier daté avec une check-list Markdown et mémorise la dernière synchro (`~/.doc_toolbox_pdf_scan.json`). |
| **Coffre critique (Drive)** | `rclone` | Sauvegarde incrémentale `copy --update` (sans suppression) des `.skim`, fiches, copies et sources `.tex`/`.md` avec journaux horodatés ; optionnel hors usage Drive. |

### Prérequis

* **macOS** (s'appuie sur `textutil`, `osascript`, `mdls`, `sips` et `iconutil`)
* **Python 3.12 ou 3.13** (`brew install python@3.12` recommandé pour profiter des binaires précompilés)
* **qpdf** (`brew install qpdf`)
* **Distribution TeX / LuaLaTeX** *(optionnel, uniquement pour la compilation LaTeX ; `compile_latex.py` ajoute automatiquement `/Library/TeX/texbin`, `/opt/homebrew/bin` et `/usr/local/bin` au `PATH` s'ils existent)*
* **Skim** *(optionnel, uniquement pour le module d'annotations Skim)*
* **rclone** *(optionnel, uniquement pour la sauvegarde distante Google Drive dans les options LaTeX)*

### Installation

```bash
git clone https://github.com/m-bertrand/doc-toolbox.git
cd doc-toolbox
./install_app.sh
```

Pour installer le lanceur sous un nom personnalisé dans `/Applications` :

```bash
./install_app.sh "MonAtelier"
```

Le script crée un environnement virtuel `.venv`, installe `requirements.txt`, génère `AppIcon.icns` si une image carrée `icon.png` est placée à la racine du dépôt, puis installe le lanceur `.app` dans `/Applications`.

Pour lancer l'interface directement depuis le terminal sans créer de lanceur :

```bash
.venv/bin/python app.py
```

### Comportement de l'interface

* **Verrouillage pendant l'exécution :** durant un traitement (`WorkerThread`), la sélection d'outil, l'édition de la liste, le glisser-déposer et les options sont verrouillés ; le journal affiche un bilan `OK / erreur(s)`.
* **Réinitialisation du dossier de sortie :** changer d'outil efface le dernier dossier de sortie et désactive *Ouvrir le dossier* jusqu'à la prochaine exécution avec dossier retourné.
* **Avertissement d'extensions :** l'ajout ou l'exécution de fichiers hors extensions déclarées signale un avertissement dans le journal sans bloquer le traitement.
* **Action QuickLaTeX :** affichée pour l'outil de compilation LaTeX afin de lancer une passe unique rapide `lualatex` (`quick_mode=True`, `no_bib=True`, `no_idx=True`).

### Structure du projet

```text
doc-toolbox/
├── app.py                     # Interface graphique PySide6
├── install_app.sh             # Script d'installation et création du lanceur .app
├── requirements.txt           # Dépendances Python
├── icon.png                   # Icône personnalisée optionnelle (PNG carré)
└── tools/
    ├── __init__.py            # Registre central des outils et de leurs options
    ├── split_pdf.py
    ├── merge_pdf.py
    ├── extract_pages.py
    ├── split_spreads.py
    ├── unlock_clean_pdf.py
    ├── skim_annotations.py
    ├── doc_to_md.py
    ├── compile_latex.py
    ├── compile_latex.py
    ├── scan_recent_pdfs.py
    └── backup_critical_rclone.py
```

### Ajouter un nouvel outil

1. Créez `tools/mon_outil.py` avec une fonction `run(file_path, options, log)` (ou `run(file_paths, options, log)` en mode `batch`).
2. Importez le module et ajoutez son entrée dans `TOOLS` dans `tools/__init__.py` (options gérées : `int`, `bool`, `str`, `choice`).
3. Relancez l'application : l'outil apparaît immédiatement dans la barre latérale.

### Dépannage

* **Autorisation Skim :** lors de la première utilisation d'*Annotations Skim*, acceptez la demande d'automatisation macOS (*Réglages Système → Confidentialité et sécurité → Automatisation*).
* **Icône sur un nouveau clone :** `AppIcon.icns` étant ignoré par `.gitignore`, placez un `icon.png` carré à la racine avant de lancer `./install_app.sh`.
* **Erreur au lancement :** consultez le fichier `error.log` généré à la racine du dépôt.
``````[cite: 1, 3, 4, 5, 6]