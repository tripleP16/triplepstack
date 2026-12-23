#!/bin/sh
# Copies triplepstack's modular skills and plugin bundle for Antigravity, Claude Code, and Codex.
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
home="$HOME/.triplepstack"
SKILLS="triplepstack-flow triplepstack-greenfield triplepstack-migration"

version() { sed -n 's/^[[:space:]]*version:[[:space:]]*"\([^"]*\)"/\1/p' "$1/SKILL.md" 2>/dev/null | head -n 1 || true; }

# This skill suite was called prod-flow before. Keep those settings.
if [ -d "$HOME/.prod-flow" ] && [ ! -e "$home" ]; then
  mv "$HOME/.prod-flow" "$home"
  echo "moved your settings from ~/.prod-flow to ~/.triplepstack"
fi
mkdir -p "$home/backup" "$home/flavors" "$home/hooks"

# Never leave backups beside skills or plugins: a second copy there would load as a duplicate.
keep() {
  backup=$(mktemp -d "$home/backup/$(date +%Y%m%d-%H%M%S)-XXXX")
  mv "$1" "$backup/"
  echo "$2 $backup"
}

was=""
for target_root in "$HOME/.agents/skills" "$HOME/.claude/skills"; do
  mkdir -p "$target_root"
  for name in $SKILLS; do
    from="$repo/skills/$name"
    to="$target_root/$name"
    if [ "$from" != "$to" ]; then
      if [ -e "$to" ]; then
        if [ -z "$was" ] && [ "$name" = "triplepstack-flow" ]; then
          was=$(version "$to")
        fi
        keep "$to" "kept your previous $name copy in"
      fi
      cp -R "$from" "$to"
      find "$to" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
      find "$to" -type f -name .DS_Store -delete 2>/dev/null || true
    fi
  done
  # Migrate legacy monolithic triplepstack and older pre-split names safely (only if our scripts are present).
  for old in triplepstack prod-flow greenfield migration; do
    if [ -e "$target_root/$old/scripts/flow.py" ] || [ -e "$target_root/$old/scripts/green.py" ] || [ -e "$target_root/$old/scripts/mig.py" ]; then
      if [ -z "$was" ] && [ "$old" = "triplepstack" ]; then
        was=$(version "$target_root/$old")
      fi
      keep "$target_root/$old" "$old has been replaced by modular triplepstack-* skills. The old copy is in"
    fi
  done
done

# Install native Antigravity plugin bundle (skills + PreToolUse guard hook) to ~/.gemini/config/plugins/triplepstack.
agy_plugins="$HOME/.gemini/config/plugins"
agy_to="$agy_plugins/triplepstack"
mkdir -p "$agy_plugins"
if [ "$repo" != "$agy_to" ]; then
  if [ -e "$agy_to" ]; then
    keep "$agy_to" "kept your previous Antigravity plugin copy in"
  fi
  mkdir -p "$agy_to/skills" "$agy_to/hooks"
  cp "$repo/plugin.json" "$agy_to/plugin.json"
  cp "$repo/hooks.json" "$agy_to/hooks.json"
  cp "$repo/hooks/guard.py" "$agy_to/hooks/guard.py"
  cp "$repo/README.md" "$agy_to/README.md"
  [ -f "$repo/LICENSE" ] && cp "$repo/LICENSE" "$agy_to/LICENSE"
  for name in $SKILLS; do
    cp -R "$repo/skills/$name" "$agy_to/skills/$name"
    find "$agy_to/skills/$name" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
    find "$agy_to/skills/$name" -type f -name .DS_Store -delete 2>/dev/null || true
  done
fi

# Copy the PreToolUse guard hook helper into ~/.triplepstack/hooks/ for optional manual setup.
if [ -d "$repo/hooks" ]; then
  cp "$repo/hooks/guard.py" "$home/hooks/guard.py"
  cp "$repo/hooks/hooks.json" "$home/hooks/hooks.json"
fi

now=$(version "$repo/skills/triplepstack-flow")
if [ -n "$was" ] && [ "$was" != "$now" ]; then
  echo "triplepstack $was -> $now installed ($SKILLS) for Antigravity, Claude Code and Codex. Restart any open session."
else
  echo "triplepstack $now installed ($SKILLS) for Antigravity, Claude Code and Codex. Restart any open session."
fi
