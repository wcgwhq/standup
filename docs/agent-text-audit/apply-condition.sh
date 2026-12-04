#!/usr/bin/env bash
# Apply an ablation condition's agent-facing text over the live tree.
# Usage: docs/agent-text-audit/apply-condition.sh A|B|C
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
COND="${1:?condition A|B|C}"
SRC="$ROOT/docs/agent-text-audit/conditions/$COND"
MANIFEST="$SRC/MANIFEST"
[[ -f "$MANIFEST" ]] || { echo "missing $MANIFEST" >&2; exit 1; }

# Paths that conditions may own (union of all MANIFESTs).
UNION="$ROOT/docs/agent-text-audit/conditions/UNION"
{
  cat "$ROOT/docs/agent-text-audit/conditions/A/MANIFEST"
  cat "$ROOT/docs/agent-text-audit/conditions/B/MANIFEST"
  cat "$ROOT/docs/agent-text-audit/conditions/C/MANIFEST"
} | sort -u > "$UNION"

# Restore owned paths: delete then copy from condition.
while IFS= read -r rel; do
  [[ -z "$rel" ]] && continue
  rm -f "$ROOT/$rel"
done < "$UNION"

while IFS= read -r rel; do
  [[ -z "$rel" ]] && continue
  mkdir -p "$ROOT/$(dirname "$rel")"
  cp "$SRC/$rel" "$ROOT/$rel"
done < "$MANIFEST"

# For B/C, stub missing skills so agents that auto-load paths don't 404 into A content.
# (Already covered: we deleted UNION paths not in MANIFEST.)

echo "applied condition $COND ($(wc -l < "$MANIFEST" | tr -d ' ') files)"
rm -f "$UNION"
