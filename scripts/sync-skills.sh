#!/usr/bin/env bash
# sync-skills.sh — keep the installed skills identical to the repo, in both
# directions of truth: the repo is canonical, and anything the live profile
# changed since the last install is backed up before it is replaced.
#
# Usage:
#   scripts/sync-skills.sh                 # every profile that carries the game skills
#   scripts/sync-skills.sh --all           # every profile with skills
#   scripts/sync-skills.sh --profile NAME  # one profile
#   scripts/sync-skills.sh --check         # report drift, change nothing
#
# Exit: 0 clean or synced, 1 drift found in --check, 2 usage error.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHECK=0
ALL=0
PROFILES=()

while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=1; shift ;;
    --all) ALL=1; shift ;;
    --profile) PROFILES+=("$2"); shift 2 ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

if [ "$ALL" -eq 1 ]; then
  for d in "$HOME"/.hermes/profiles/*/; do
    [ -d "$d/skills" ] && PROFILES+=("$(basename "$d")")
  done
elif [ ${#PROFILES[@]} -eq 0 ]; then
  # Default to every profile that already plays. A profile carrying the game
  # skills is a play profile, so a new game bot is picked up the moment it has
  # them. The pair that stood here named a profile that no longer exists
  # (`extremophilia` for `extremophilia-actual-play`), and the run then printed
  # "skills in sync" without ever having looked at it: a green light for a check
  # that did not run.
  for d in "$HOME"/.hermes/profiles/*/; do
    # a directory with skills in it, not an empty leftover: an old sync left
    # `skills/ttrpg` bare in a profile that has never played a game
    if [ -n "$(ls -A "$d/skills/ttrpg" 2>/dev/null)" ]; then
      PROFILES+=("$(basename "$d")")
    fi
  done
  if [ ${#PROFILES[@]} -eq 0 ]; then
    echo "no profile carries the game skills; nothing to sync" >&2
    exit 2
  fi
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP="$REPO/campaigns/.skill-sync/$STAMP"
drift=0
changed=0

sync_one() {
  local profile="$1" src="$2" dest="$3" label="$4"
  if [ -d "$src" ]; then
    if [ -d "$dest" ] && diff -rq --exclude=.DS_Store "$src" "$dest" >/dev/null 2>&1; then
      return 0
    fi
    drift=$((drift + 1))
    [ "$CHECK" -eq 1 ] && { echo "  DRIFT $profile/$label"; return 0; }
    [ -d "$dest" ] && mkdir -p "$BACKUP/$profile/ttrpg/$label" && cp -R "$dest"/. "$BACKUP/$profile/ttrpg/$label/"
    mkdir -p "$dest"
    cp -R "$src"/. "$dest/"
    changed=$((changed + 1))
    echo "  synced $profile/$label"
  else
    local file="$src"
    [ -f "$file" ] || return 0
    if [ -f "$dest/SKILL.md" ] && cmp -s "$file" "$dest/SKILL.md"; then
      return 0
    fi
    drift=$((drift + 1))
    [ "$CHECK" -eq 1 ] && { echo "  DRIFT $profile/$label"; return 0; }
    if [ -f "$dest/SKILL.md" ]; then
      mkdir -p "$BACKUP/$profile/ttrpg/$label"
      cp "$dest/SKILL.md" "$BACKUP/$profile/ttrpg/$label/SKILL.md"
    fi
    mkdir -p "$dest"
    cp "$file" "$dest/SKILL.md"
    changed=$((changed + 1))
    echo "  synced $profile/$label"
  fi
}

for profile in "${PROFILES[@]}"; do
  [ -d "$HOME/.hermes/profiles/$profile" ] || { echo "no profile: $profile"; continue; }
  root="$HOME/.hermes/profiles/$profile/skills/ttrpg"
  echo "profile: $profile"

  # a stray copy at the skills root duplicates the registered name
  for stray in "$HOME/.hermes/profiles/$profile/skills"/ttrpg-*; do
    [ -d "$stray" ] || continue
    name="$(basename "$stray")"
    drift=$((drift + 1))
    [ "$CHECK" -eq 1 ] && { echo "  STRAY $profile/$name (outside ttrpg/)"; continue; }
    mkdir -p "$BACKUP/$profile"
    mv "$stray" "$BACKUP/$profile/$name"
    echo "  moved stray $name to backup"
  done

  for f in "$REPO"/bot/skills/*.md; do
    [ -f "$f" ] || continue
    name="$(awk '/^name:[[:space:]]*/{sub(/^name:[[:space:]]*/, ""); gsub(/"/, ""); print; exit}' "$f")"
    [ -n "$name" ] || name="$(basename "$f" .md)"
    sync_one "$profile" "$f" "$root/$name" "$name"
  done
  # Directory skills live at bot/skills/<name>/; `references/` is handled on its
  # own below so it cannot be installed twice.
  for d in "$REPO"/bot/skills/*/; do
    [ -d "$d" ] || continue
    name="$(basename "$d")"
    case "$name" in references) continue ;; esac
    sync_one "$profile" "$d" "$root/$name" "$name"
  done

  # Shared doctrine prose. The skill files point at it as `references/<topic>.md`,
  # which resolves against the installed skills root, so it installs as a sibling
  # of the skills rather than inside any one of them. It carries no SKILL.md and
  # is therefore not a skill; it is a file the bot reads, and a doctrine pointer
  # that resolves to nothing is a doctrine the bot does not have.
  sync_one "$profile" "$REPO/bot/skills/references" "$root/references" "references"
done

if [ "$CHECK" -eq 1 ] && [ "$drift" -gt 0 ]; then
  echo "drift: $drift"
  exit 1
fi
[ "$CHECK" -eq 1 ] && echo "skills in sync"
[ "$changed" -gt 0 ] && echo "backups: ${BACKUP#"$REPO"/}"
exit 0
