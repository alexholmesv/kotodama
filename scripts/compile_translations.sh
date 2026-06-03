#!/usr/bin/env bash
# compile_translations.sh — Extract, initialise, and compile gettext translations
# for a single Kotodama vessel.
#
# Usage:
#   ./scripts/compile_translations.sh <vessel_slug> [locale_code]
#
# Arguments:
#   vessel_slug   Required. Slug of the target vessel (e.g. bigyes, dojodesk).
#   locale_code   Optional. BCP-47 locale to initialise if it does not yet exist
#                 (e.g. es, ca, ja). Skipped when the locale dir already exists.
#
# Output:
#   instances/<vessel_slug>/translations/<locale>/LC_MESSAGES/messages.po  (extracted)
#   instances/<vessel_slug>/translations/<locale>/LC_MESSAGES/messages.mo  (compiled)
#
# Prerequisites:
#   - Python environment with Flask-Babel installed (pip install Flask-Babel)
#   - Run from the Kotodama project root

set -euo pipefail

# ── Argument validation ──────────────────────────────────────────────────────
VESSEL_SLUG="${1:-}"
LOCALE_CODE="${2:-}"

if [[ -z "$VESSEL_SLUG" ]]; then
  echo "Error: vessel_slug is required." >&2
  echo "Usage: $0 <vessel_slug> [locale_code]" >&2
  exit 1
fi

# ── Path setup ───────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
VESSEL_DIR="$PROJECT_ROOT/instances/$VESSEL_SLUG"
TRANSLATIONS_DIR="$VESSEL_DIR/translations"
POT_FILE="$TRANSLATIONS_DIR/messages.pot"

# Source template directories to scan (instance-specific + archetype fallback)
TEMPLATE_DIRS=(
  "$VESSEL_DIR/templates"
  "$PROJECT_ROOT/templates_forge"
)

if [[ ! -d "$VESSEL_DIR" ]]; then
  echo "Error: Vessel directory not found: $VESSEL_DIR" >&2
  exit 1
fi

mkdir -p "$TRANSLATIONS_DIR"

echo "==> [1/3] Extracting translatable strings for vessel: $VESSEL_SLUG"

# Build the -d (input directory) args dynamically — only include dirs that exist
INPUT_ARGS=()
for dir in "${TEMPLATE_DIRS[@]}"; do
  if [[ -d "$dir" ]]; then
    INPUT_ARGS+=("-d" "$dir")
  fi
done

# Also extract from vessel-specific Python source if present
VESSEL_PYTHON_DIR="$PROJECT_ROOT/vessel_engine"
if [[ -d "$VESSEL_PYTHON_DIR" ]]; then
  INPUT_ARGS+=("-d" "$VESSEL_PYTHON_DIR")
fi

pybabel extract \
  --input-dirs="${VESSEL_DIR}/templates,${PROJECT_ROOT}/vessel_engine,${PROJECT_ROOT}/templates_forge" \
  --output-file="$POT_FILE" \
  --mapping-file="$PROJECT_ROOT/babel.cfg" \
  --sort-output \
  --no-location \
  2>/dev/null || \
pybabel extract \
  --input-dirs="${VESSEL_DIR}/templates,${PROJECT_ROOT}/vessel_engine,${PROJECT_ROOT}/templates_forge" \
  --output-file="$POT_FILE" \
  --sort-output \
  --no-location

echo "    Extracted to: $POT_FILE"

# ── Initialise new locale ────────────────────────────────────────────────────
if [[ -n "$LOCALE_CODE" ]]; then
  LOCALE_DIR="$TRANSLATIONS_DIR/$LOCALE_CODE/LC_MESSAGES"
  PO_FILE="$LOCALE_DIR/messages.po"

  if [[ -f "$PO_FILE" ]]; then
    echo "==> [2/3] Locale '$LOCALE_CODE' already exists — running update instead of init"
    pybabel update \
      --input-file="$POT_FILE" \
      --output-dir="$TRANSLATIONS_DIR" \
      --locale="$LOCALE_CODE"
  else
    echo "==> [2/3] Initialising new locale: $LOCALE_CODE"
    pybabel init \
      --input-file="$POT_FILE" \
      --output-dir="$TRANSLATIONS_DIR" \
      --locale="$LOCALE_CODE"
  fi
else
  echo "==> [2/3] No locale_code provided — updating all existing locales"
  for locale_dir in "$TRANSLATIONS_DIR"/*/; do
    locale_name="$(basename "$locale_dir")"
    po_file="$locale_dir/LC_MESSAGES/messages.po"
    if [[ -f "$po_file" ]]; then
      echo "    Updating locale: $locale_name"
      pybabel update \
        --input-file="$POT_FILE" \
        --output-dir="$TRANSLATIONS_DIR" \
        --locale="$locale_name"
    fi
  done
fi

# ── Compile all .po → .mo ────────────────────────────────────────────────────
echo "==> [3/3] Compiling all .po files to .mo"
pybabel compile \
  --directory="$TRANSLATIONS_DIR" \
  --use-fuzzy

echo ""
echo "Done. Compiled translations are in: $TRANSLATIONS_DIR"
echo ""
echo "Next steps:"
echo "  1. Edit the .po files under $TRANSLATIONS_DIR/<locale>/LC_MESSAGES/"
echo "  2. Re-run this script (without a locale argument) to recompile."
echo "  3. Enable allow_multilang in the vessel's Runes via the Scrying Pool."
