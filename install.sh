#!/usr/bin/env bash
# Install a Data Management skill into the current VS Code workspace.
# Usage: ./install.sh <skill-name>
# Example: ./install.sh datacite-author-xml
set -euo pipefail

REPO_URL="https://github.com/open-AIMS/data-management-skills.git"
SKILL="${1:-}"

if [[ -z "$SKILL" ]]; then
  echo "Usage: ./install.sh <skill-name>" >&2
  echo "e.g.   ./install.sh datacite-author-xml" >&2
  exit 1
fi

DEST=".github/skills/$SKILL"
mkdir -p ".github/skills"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

git clone --depth 1 --filter=blob:none --sparse "$REPO_URL" "$TMP"
git -C "$TMP" sparse-checkout set ".github/skills/$SKILL"

if [[ ! -d "$TMP/.github/skills/$SKILL" ]]; then
  echo "Skill '$SKILL' not found in $REPO_URL" >&2
  exit 1
fi

cp -r "$TMP/.github/skills/$SKILL" "$DEST"
echo "Installed '$SKILL' into $DEST"
echo "Reload the VS Code window to make it available to Copilot."
