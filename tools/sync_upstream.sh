#!/usr/bin/env bash
# Replay local patches in a clean candidate checkout. Never starts containers.
set -euo pipefail
mode=${1:---check}
target=${2:-}
if [[ $mode != --check && $mode != --apply ]] || [[ ! $target =~ ^[0-9a-f]{40}$ ]]; then
  printf 'Usage: %s --check|--apply <fetched upstream 40-character commit>\n' "$0" >&2
  exit 2
fi
root=$(git -C "$(dirname "${BASH_SOURCE[0]}")/.." rev-parse --show-toplevel)
cd "$root"
if [[ $(git symbolic-ref --quiet --short HEAD) != local/custom ]]; then
  printf 'Refusing: expected local/custom in a candidate checkout.\n' >&2
  exit 1
fi
if [[ -n $(git status --porcelain=v1 --untracked-files=all) ]]; then
  printf 'Refusing: preserve the current staged, unstaged and untracked changes first.\n' >&2
  exit 1
fi
for operation in rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do
  if [[ -e $(git rev-parse --git-path "$operation") ]]; then
    printf 'Refusing: Git operation in progress (%s).\n' "$operation" >&2
    exit 1
  fi
done
old_base=$(git rev-parse --verify local/base^{commit})
old_custom=$(git rev-parse --verify HEAD)
git cat-file -e "$target^{commit}"
git merge-base --is-ancestor "$target" origin/main
git merge-base --is-ancestor "$old_base" "$target"
git merge-base --is-ancestor "$old_base" "$old_custom"
printf 'root=%s\nold_base=%s\nold_custom=%s\ntarget=%s\n' "$root" "$old_base" "$old_custom" "$target"
if [[ $target == "$old_base" ]]; then
  printf 'Already on this upstream base; no changes.\n'
  exit 0
fi
if [[ $mode == --check ]]; then
  printf 'Check only. Review the upstream diff, then use --apply in this candidate checkout.\n'
  exit 0
fi
backup="backup/custom-$(date -u +%Y%m%dT%H%M%SZ)-${old_custom:0:12}"
git tag "$backup" "$old_custom"
printf 'backup_tag=%s\n' "$backup"
if ! git rebase --onto "$target" "$old_base" local/custom; then
  printf 'Stopped on conflict. local/base is unchanged; backup=%s (%s).\n' "$backup" "$old_custom" >&2
  printf 'Inspect and resolve each conflict, or use git rebase --abort. Never reset from a relative reflog position.\n' >&2
  exit 1
fi
git update-ref refs/heads/local/base "$target" "$old_base"
git diff --check "$target" HEAD
printf 'new_base=%s\nnew_custom=%s\nRun the scoped regression and independent review before building.\n' "$target" "$(git rev-parse HEAD)"
