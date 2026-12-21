#!/usr/bin/env bash
# Commit local-only files (ignored by git) to the orphan branch "private" and push it
# to the "forgejo" remote. The working tree and the normal index are not touched.
# Usage: scripts/sync-private.sh [--pull]
#   --pull  restore the private files from forgejo/private into the working tree
set -euo pipefail

remote=forgejo
branch=private
paths=(AGENTS.md CLAUDE.md AGENTS.local.md CLAUDE.local.md ROADMAP.md docs/local)

cd "$(git rev-parse --show-toplevel)"
git remote get-url "$remote" >/dev/null

if [[ ${1:-} == --pull ]]; then
	git fetch -q "$remote" "$branch"
	git archive "$remote/$branch" | tar -x -k -f - || {
		echo "sync-private: some files already exist locally and were kept" >&2
	}
	exit 0
fi

existing=()
for p in "${paths[@]}"; do
	[[ -e $p || -L $p ]] && existing+=("$p")
done
if ((${#existing[@]} == 0)); then
	echo "sync-private: no private files found" >&2
	exit 1
fi

index=$(mktemp)
trap 'rm -f "$index"' EXIT
rm -f "$index"

# Start from the remote tree so files that exist only on another host are kept.
# Local copies win for files present here; deletions are not propagated.
parent=()
if git fetch -q "$remote" "$branch" 2>/dev/null; then
	git update-ref "refs/heads/$branch" "$remote/$branch"
	GIT_INDEX_FILE=$index git read-tree "$branch"
	parent=(-p "$branch")
fi
GIT_INDEX_FILE=$index git add -f -- "${existing[@]}"
tree=$(GIT_INDEX_FILE=$index git write-tree)

if ((${#parent[@]})) && [[ $(git rev-parse "$branch^{tree}") == "$tree" ]]; then
	echo "sync-private: nothing changed"
	exit 0
fi

commit=$(git commit-tree "$tree" "${parent[@]}" -m "sync private files")
git update-ref "refs/heads/$branch" "$commit"
git push -q "$remote" "refs/heads/$branch:refs/heads/$branch"
echo "sync-private: pushed $branch at ${commit:0:12}"
