#!/bin/zsh
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_NAME="${1:-Doc Toolbox}"
APP_BUNDLE="/Applications/${APP_NAME}.app"

# Sélection d'une version de Python disposant de binaires précompilés
PYTHON_BIN=""
for candidate in \
    /opt/homebrew/bin/python3.12 \
    /opt/homebrew/bin/python3.13 \
    /usr/local/bin/python3.12 \
    /usr/local/bin/python3.13 \
    "$(command -v python3 || true)"; do
    if [[ -n "$candidate" && -x "$candidate" ]]; then
        PYTHON_BIN="$candidate"
        break
    fi
done

if [[ -z "$PYTHON_BIN" ]]; then
    echo "Erreur : Python 3 introuvable. Installe-le avec : brew install python@3.12"
    exit 1
fi

echo "Dépôt : $REPO_DIR"
echo "Python : $PYTHON_BIN ($("$PYTHON_BIN" --version))"

if ! command -v qpdf >/dev/null 2>&1 && [[ ! -x /opt/homebrew/bin/qpdf && ! -x /usr/local/bin/qpdf ]]; then
    echo "Attention : qpdf n'est pas installé (requis pour Découper et Déverrouiller)."
    echo "Installe-le avec : brew install qpdf"
fi

# Environnement virtuel et dépendances
if [[ ! -d "$REPO_DIR/.venv" ]]; then
    echo "Création de l'environnement virtuel..."
    "$PYTHON_BIN" -m venv "$REPO_DIR/.venv"
fi

echo "Installation des dépendances Python..."
"$REPO_DIR/.venv/bin/pip" install --upgrade pip >/dev/null
"$REPO_DIR/.venv/bin/pip" install --only-binary=:all: -r "$REPO_DIR/requirements.txt"

# Génération de l'icône .icns si icon.png est présent
if [[ -f "$REPO_DIR/icon.png" && ! -f "$REPO_DIR/AppIcon.icns" ]]; then
    echo "Génération de AppIcon.icns depuis icon.png..."
    ICONSET_DIR="/tmp/DocToolbox_AppIcon.iconset"
    rm -rf "$ICONSET_DIR"
    mkdir -p "$ICONSET_DIR"
    for size in 16 32 128 256 512; do
        sips -s format png -z $size $size "$REPO_DIR/icon.png" --out "$ICONSET_DIR/icon_${size}x${size}.png" >/dev/null
        double=$((size * 2))
        sips -s format png -z $double $double "$REPO_DIR/icon.png" --out "$ICONSET_DIR/icon_${size}x${size}@2x.png" >/dev/null
    done
    iconutil -c icns "$ICONSET_DIR" -o "$REPO_DIR/AppIcon.icns"
    rm -rf "$ICONSET_DIR"
fi

# Création du lanceur macOS .app
echo "Création de $APP_BUNDLE..."
rm -rf "$APP_BUNDLE"
mkdir -p "$APP_BUNDLE/Contents/MacOS" "$APP_BUNDLE/Contents/Resources"

if [[ -f "$REPO_DIR/AppIcon.icns" ]]; then
    cp "$REPO_DIR/AppIcon.icns" "$APP_BUNDLE/Contents/Resources/AppIcon.icns"
fi

cat << EOF > "$APP_BUNDLE/Contents/Info.plist"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>${APP_NAME}</string>
    <key>CFBundleDisplayName</key>
    <string>${APP_NAME}</string>
    <key>CFBundleExecutable</key>
    <string>launcher</string>
    <key>CFBundleIdentifier</key>
    <string>local.doctoolbox.app</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
EOF

cat << EOF > "$APP_BUNDLE/Contents/MacOS/launcher"
#!/bin/zsh
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export DOCTOOLBOX_NAME="${APP_NAME}"
cd "${REPO_DIR}"
exec "${REPO_DIR}/.venv/bin/python" "${REPO_DIR}/app.py" 2>> "${REPO_DIR}/error.log"
EOF

chmod +x "$APP_BUNDLE/Contents/MacOS/launcher"
touch "$APP_BUNDLE"

echo "Installation terminée. Tu peux lancer '${APP_NAME}' depuis /Applications ou Spotlight."
