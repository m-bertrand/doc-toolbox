from . import (
    doc_to_md,
    extract_pages,
    merge_pdf,
    skim_annotations,
    split_pdf,
    compile_latex,
    convert_doc,
    split_spreads,
    unlock_clean_pdf,
)

TOOLS = [
    {
        "id": "split_pdf",
        "name": "Découper un PDF",
        "description": "Divise un PDF volumineux en blocs équilibrés prêts pour une IA (via qpdf).",
        "extensions": [".pdf"],
        "mode": "per_file",
        "runner": split_pdf.run,
        "options": [
            {
                "key": "pages_per_chunk",
                "label": "Pages max par bloc",
                "type": "int",
                "default": 100,
                "min": 1,
                "max": 2000,
            }
        ],
    },
    {
        "id": "merge_pdf",
        "name": "Fusionner des PDF",
        "description": "Assemble les PDF dans l'ordre de la liste ci-dessous (réordonne avec les flèches ou à la souris).",
        "extensions": [".pdf"],
        "mode": "batch",
        "runner": merge_pdf.run,
        "options": [
            {
                "key": "output_name",
                "label": "Nom du fichier final",
                "type": "str",
                "default": "",
                "placeholder": "Vide = <premier_fichier>_fusion.pdf",
            },
            {
                "key": "add_bookmarks",
                "label": "Créer un signet dans le sommaire pour chaque PDF",
                "type": "bool",
                "default": True,
            },
        ],
    },
    {
        "id": "extract_pages",
        "name": "Extraire / supprimer des pages",
        "description": "Isole ou retire des pages précises d'un PDF à partir d'une plage libre.",
        "extensions": [".pdf"],
        "mode": "per_file",
        "runner": extract_pages.run,
        "options": [
            {
                "key": "action",
                "label": "Action",
                "type": "choice",
                "choices": ["Extraire ces pages", "Supprimer ces pages"],
                "default": "Extraire ces pages",
            },
            {
                "key": "pages",
                "label": "Pages",
                "type": "str",
                "default": "",
                "placeholder": "Ex : 1-12, 45, 78-fin",
            },
        ],
    },
    {
        "id": "split_spreads",
        "name": "Scinder doubles pages",
        "description": "Coupe en deux les planches numérisées en double page et rogne les bordures extérieures si besoin.",
        "extensions": [".pdf"],
        "mode": "per_file",
        "runner": split_spreads.run,
        "options": [
            {
                "key": "landscape_only",
                "label": "Ne scinder que les pages en paysage (largeur supérieure à la hauteur)",
                "type": "bool",
                "default": True,
            },
            {
                "key": "skip_first",
                "label": "Conserver la 1re page entière (couverture)",
                "type": "bool",
                "default": False,
            },
            {
                "key": "skip_last",
                "label": "Conserver la dernière page entière",
                "type": "bool",
                "default": False,
            },
            {
                "key": "margin_trim_pct",
                "label": "Rogner les bordures extérieures (%)",
                "type": "int",
                "default": 0,
                "min": 0,
                "max": 25,
            },
            {
                "key": "rtl",
                "label": "Ordre droite vers gauche",
                "type": "bool",
                "default": False,
            },
        ],
    },
    {
        "id": "unlock_clean_pdf",
        "name": "Déverrouiller / nettoyer PDF",
        "description": "Supprime les restrictions (copie/impression), efface les métadonnées et assainit le fichier.",
        "extensions": [".pdf"],
        "mode": "per_file",
        "runner": unlock_clean_pdf.run,
        "options": [
            {
                "key": "password",
                "label": "Mot de passe",
                "type": "str",
                "default": "",
                "placeholder": "Laisser vide si aucun mot de passe d'ouverture",
            },
            {
                "key": "clear_metadata",
                "label": "Effacer les métadonnées (auteur, titre, logiciel...)",
                "type": "bool",
                "default": True,
            },
            {
                "key": "optimize",
                "label": "Nettoyer les objets inutilisés et compresser les flux",
                "type": "bool",
                "default": True,
            },
        ],
    },
    {
        "id": "skim_annotations",
        "name": "Annotations Skim",
        "description": "Sauvegarde les PDF ouverts dans Skim et exporte les annotations .skim triées par page (ou traite les fichiers de la liste).",
        "extensions": [".skim", ".pdf"],
        "mode": "batch",
        "allow_empty_files": True,
        "runner": skim_annotations.run,
        "options": [
            {
                "key": "source",
                "label": "Source",
                "type": "choice",
                "choices": [
                    "Documents ouverts dans Skim (sauvegarde auto)",
                    "Fichiers déposés dans la liste (.skim ou .pdf)",
                ],
                "default": "Documents ouverts dans Skim (sauvegarde auto)",
            },
            {
                "key": "output_format",
                "label": "Format de sortie",
                "type": "choice",
                "choices": [
                    "RTF (format actuel)",
                    "Markdown (.md)",
                    "RTF + Markdown",
                ],
                "default": "RTF (format actuel)",
            },
        ],
    },
    {
        "id": "doc_to_md",
        "name": "Convertir en Markdown",
        "description": "Convertit des fichiers PDF ou RTF en Markdown en préservant la mise en forme.",
        "extensions": [".pdf", ".rtf", ".md", ".markdown"],
        "mode": "per_file",
        "runner": doc_to_md.run,
        "options": [
            {
                "key": "keep_styles",
                "label": "Conserver gras, italique, soulignement et couleurs",
                "type": "bool",
                "default": True,
            }
        ],
    },
]

from . import scan_recent_pdfs

TOOLS = [
    *TOOLS,
    {
        "id": "compile_latex",
        "name": "Compiler LaTeX (LuaLaTeX)",
        "description": "Compile un .tex avec lualatex, biber (si .bcf), makeindex (si .idx) et sauvegarde optionnelle sur Drive via rclone.",
        "extensions": [".tex"],
        "mode": "per_file",
        "runner": compile_latex.run,
        "options": [
            {"key": "quick_mode", "type": "bool", "label": "Compilation rapide (passe unique, quicklatex)", "default": False},
            {
                "key": "save_drive",
                "label": "Sauvegarder sur Google Drive (rclone)",
                "type": "bool",
                "default": False,
            },
            {
                "key": "remote_root",
                "label": "Dossier distant rclone",
                "type": "str",
                "default": "gdrive:Sauvegardes_textes_recherche",
            },
        ],
    },
    {"id":"convert_doc","name":"Convertir un document","description":"Convertit PDF, Markdown, HTML, RTF ou TEX vers EPUB, DOCX, HTML ou TXT.","extensions":[".pdf",".md",".html",".htm",".rtf",".tex",".txt"],"mode":"per_file","runner":convert_doc.run,"options":[{"key":"format","label":"Format cible","type":"choice","choices":["epub","docx","html","txt"],"default":"epub"},{"key":"toc","label":"Inclure une table des matières","type":"bool","default":True}]},
    {
        "name": "Nouveaux PDF (Drive)",
        "description": (
            "Scanne Philosophie, SES et Recherche pour lister et copier dans un dossier dédié "
            "de Téléchargements les PDF ajoutés depuis une date donnée."
        ),
        "runner": scan_recent_pdfs.run,
        "mode": "batch",
        "allow_empty_files": True,
        "extensions": [],
        "options": [
            {
                "key": "since_date",
                "label": "Depuis la date",
                "type": "str",
                "default": scan_recent_pdfs.get_default_since_date(),
                "placeholder": "JJ/MM/AAAA, AAAA-MM-JJ ou ex. 7j",
            },
            {
                "key": "scan_philo",
                "label": "Scanner Philosophie",
                "type": "bool",
                "default": True,
            },
            {
                "key": "scan_ses",
                "label": "Scanner SES",
                "type": "bool",
                "default": True,
            },
            {
                "key": "scan_recherche",
                "label": "Scanner Recherche",
                "type": "bool",
                "default": True,
            },
            {
                "key": "date_mode",
                "label": "Critère de date",
                "type": "choice",
                "choices": [
                    scan_recent_pdfs.DATE_MODE_ADDED,
                    scan_recent_pdfs.DATE_MODE_MODIFIED,
                    scan_recent_pdfs.DATE_MODE_CREATED,
                ],
                "default": scan_recent_pdfs.DATE_MODE_ADDED,
            },
            {
                "key": "copy_to_folder",
                "label": "Copier les PDF dans un dossier dédié (Téléchargements)",
                "type": "bool",
                "default": True,
            },
            {
                "key": "staging_name",
                "label": "Nom du dossier de copie",
                "type": "str",
                "default": scan_recent_pdfs.get_default_staging_name(),
                "placeholder": "PDFs_a_envoyer_Drive_AAAA-MM-JJ",
            },
            {
                "key": "export_md",
                "label": "Générer une check-list Markdown (00_liste_pdfs.md)",
                "type": "bool",
                "default": True,
            },
            {
                "key": "save_marker",
                "label": "Mémoriser aujourd'hui comme dernier point de synchro",
                "type": "bool",
                "default": False,
            },
        ],
    },
]
