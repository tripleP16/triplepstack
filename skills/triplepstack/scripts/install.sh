#!/bin/sh
# Copies triplepstack to where Claude Code, Codex and Gemini look for skills. Run it again to update.
set -eu
name=triplepstack
from=$(cd "$(dirname "$0")/.." && pwd)
home="$HOME/.$name"
version() { sed -n 's/^  version: "\(.*\)"$/\1/p' "$1/SKILL.md" 2>/dev/null || true; }

# This skill was called prod-flow before. Keep those settings.
if [ -d "$HOME/.prod-flow" ] && [ ! -e "$home" ]; then
  mv "$HOME/.prod-flow" "$home"
  echo "moved your settings from ~/.prod-flow to ~/.$name"
fi
mkdir -p "$home/backup" "$home/flavors"

# Never beside the skill: a second copy there would load as a duplicate.
keep() {
  backup=$(mktemp -d "$home/backup/$(date +%Y%m%d-%H%M%S)-XXXX")
  mv "$1" "$backup/"
  echo "$2 $backup"
}

was=""
for skills in "$HOME/.agents/skills" "$HOME/.claude/skills"; do
  to="$skills/$name"
  if [ "$from" != "$to" ]; then
    if [ -e "$to" ]; then
      was=$(version "$to")
      keep "$to" "kept your previous copy in"
    fi
    mkdir -p "$skills"
    cp -R "$from" "$to"
  fi
  # Older names of this skill, and the two that used to be separate.
  for old in prod-flow greenfield migration; do
    if [ -e "$skills/$old/scripts/flow.py" ] || [ -e "$skills/$old/scripts/green.py" ] || [ -e "$skills/$old/scripts/mig.py" ]; then
      keep "$skills/$old" "$old is now part of $name. The old copy is in"
    fi
  done
done

# Claude Code only: start it by name, so it costs nothing until used. The other tools do not know this setting.
skill="$HOME/.claude/skills/$name/SKILL.md"
if ! grep -q '^disable-model-invocation:' "$skill"; then
  awk 'NR > 1 && /^---$/ && !done { print "disable-model-invocation: true"; done = 1 } { print }' "$skill" > "$skill.tmp"
  mv "$skill.tmp" "$skill"
fi

now=$(version "$from")
if [ -n "$was" ] && [ "$was" != "$now" ]; then
  echo "$name $was -> $now, for Claude Code, Codex and Gemini. Restart any open session."
else
  echo "$name $now installed for Claude Code, Codex and Gemini. Restart any open session."
fi
