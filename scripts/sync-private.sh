#!/usr/bin/env bash
# Keep local-only files (ignored by git) on the orphan branch "private" of the "forgejo" remote.
# The working tree and the normal index are not touched except for the private files.
#
# Usage:
#   scripts/sync-private.sh --pull [--force]   replace the local private files with forgejo/private
#   scripts/sync-private.sh                    push the local private files to forgejo/private
#
# Pull before editing and push after. A push is refused when forgejo/private moved since the
# last pull or push from this checkout. A pull is refused when local private files have changes
# that were never pushed; --force discards them.
set -euo pipefail

remote=forgejo
branch=private
paths=(AGENTS.md CLAUDE.md AGENTS.local.md CLAUDE.local.md ROADMAP.md docs/local)

cd "$(git rev-parse --show-toplevel)"
git remote get-url "$remote" >/dev/null
base_file="$(git rev-parse --git-dir)/private-sync-base"
base=$(cat "$base_file" 2>/dev/null || true)

index=$(mktemp)
extract=$(mktemp -d)
trap 'rm -rf "$index" "$extract"' EXIT
rm -f "$index"

local_tree() {
	rm -f "$index"
	local existing=()
	for p in "${paths[@]}"; do
		if [[ -e $p || -L $p ]]; then existing+=("$p"); fi
	done
	if ((${#existing[@]})); then
		# errexit does not reach into $(...), so fail the substitution explicitly
		GIT_INDEX_FILE=$index git add -f -- "${existing[@]}" || return
	fi
	GIT_INDEX_FILE=$index git write-tree
}

remote_head=""
if git fetch -q "$remote" "$branch" 2>/dev/null; then
	remote_head=$(git rev-parse "$remote/$branch")
fi

if [[ ${1:-} == --pull ]]; then
	[[ -n $remote_head ]] || { echo "sync-private: $remote/$branch does not exist" >&2; exit 1; }
	if [[ ${2:-} != --force ]]; then
		current=$(local_tree)
		empty=$(git hash-object -t tree /dev/null)
		known=${base:-$remote_head}
		if [[ $current != "$empty" ]] &&
			[[ $current != "$(git rev-parse "$known^{tree}")" ]] &&
			[[ $current != "$(git rev-parse "$remote_head^{tree}")" ]]; then
			echo "sync-private: local private files have unpushed changes; push them or use --pull --force" >&2
			exit 1
		fi
	fi
	# extract first, then replace only the allowlisted paths
	git archive "$remote_head" | tar -x -f - -C "$extract"
	for p in "${paths[@]}"; do
		rm -rf -- "$p"
		if [[ -e $extract/$p || -L $extract/$p ]]; then
			mkdir -p -- "$(dirname -- "$p")"
			mv -- "$extract/$p" "$p"
		fi
	done
	echo "$remote_head" >"$base_file"
	echo "sync-private: pulled ${remote_head:0:12}"
	exit 0
fi

if [[ -n $remote_head && $remote_head != "$base" ]]; then
	echo "sync-private: $remote/$branch moved since this checkout last synced; run --pull first" >&2
	exit 1
fi

tree=$(local_tree)
if [[ -n $remote_head && $(git rev-parse "$remote_head^{tree}") == "$tree" ]]; then
	echo "sync-private: nothing changed"
	exit 0
fi

parent=()
[[ -n $remote_head ]] && parent=(-p "$remote_head")
commit=$(git commit-tree "$tree" "${parent[@]}" -m "sync private files")
git push -q "$remote" "$commit:refs/heads/$branch"
echo "$commit" >"$base_file"
echo "sync-private: pushed ${commit:0:12}"
