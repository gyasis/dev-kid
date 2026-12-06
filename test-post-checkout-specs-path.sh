#!/bin/bash
# Test script for the post-checkout hook's tasks.md lookup.
#
# The hook that scripts/init.sh installs links the root tasks.md to the
# current branch's Spec Kit tasks file. It looks first where Spec Kit puts the
# file: the .specify/feature.json pointer, then specs/<branch>/. Then it tries
# .specify/specs/<branch>/. When it finds nothing, it leaves tasks.md alone.
#
# The cases: each of the three layouts, specs/ before .specify/specs/, a
# correct link, a link or a tracked file with no candidate, a stale link,
# and the DEVKID_NO_AUTOSYMLINK off-switch.
set -e

echo "🧪 Testing: post-checkout hook finds Spec Kit tasks.md"
echo "======================================================="
echo ""

RED='\033[0;31m'
GREEN='\033[0;32m'
NC='\033[0m'

PASSED=0
FAILED=0

test_result() {
    if [ "$1" -eq 0 ]; then
        echo -e "${GREEN}✅ PASS${NC}: $2"
        PASSED=$((PASSED + 1))
    else
        echo -e "${RED}❌ FAIL${NC}: $2"
        FAILED=$((FAILED + 1))
    fi
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# Extract the hook body exactly as init.sh writes it.
HOOK="$WORK/post-checkout"
awk "/^cat > .git\/hooks\/post-checkout << 'EOF'\$/{f=1;next} f&&/^EOF\$/{exit} f" \
    "$SCRIPT_DIR/scripts/init.sh" > "$HOOK"
chmod +x "$HOOK"
[ -s "$HOOK" ]
test_result $? "hook body extracted from scripts/init.sh"

# new_repo <name> <branch>: a git repo with one commit, on <branch>
new_repo() {
    local d="$WORK/$1"
    mkdir -p "$d"
    git -C "$d" init -q -b "$2"
    git -C "$d" config user.email t@t
    git -C "$d" config user.name t
    git -C "$d" commit -q --allow-empty -m init
    echo "$d"
}

run_hook() { (cd "$1" && env -u DEVKID_NO_AUTOSYMLINK "$HOOK" >/dev/null 2>&1); }

# 1. specs/<branch>/ layout gets linked
R=$(new_repo specs-layout 001-feat)
mkdir -p "$R/specs/001-feat" && echo "- [ ] T001 a" > "$R/specs/001-feat/tasks.md"
run_hook "$R"
[ -L "$R/tasks.md" ] && [ "$(readlink "$R/tasks.md")" = "specs/001-feat/tasks.md" ]
test_result $? "specs/<branch>/tasks.md is linked"

# 2. older .specify/specs/<branch>/ layout still works
R=$(new_repo specify-layout 002-feat)
mkdir -p "$R/.specify/specs/002-feat" && echo "- [ ] T001 a" > "$R/.specify/specs/002-feat/tasks.md"
run_hook "$R"
[ "$(readlink "$R/tasks.md")" = ".specify/specs/002-feat/tasks.md" ]
test_result $? ".specify/specs/<branch>/tasks.md is linked"

# 3. specs/ wins over .specify/specs/ when both exist
R=$(new_repo both-layouts 003-feat)
mkdir -p "$R/specs/003-feat" "$R/.specify/specs/003-feat"
echo x > "$R/specs/003-feat/tasks.md"; echo y > "$R/.specify/specs/003-feat/tasks.md"
run_hook "$R"
[ "$(readlink "$R/tasks.md")" = "specs/003-feat/tasks.md" ]
test_result $? "specs/<branch> preferred over .specify/specs/<branch>"

# 4. .specify/feature.json pointer counts (folder name differs from branch)
R=$(new_repo feature-json other-branch)
mkdir -p "$R/specs/004-thing" "$R/.specify"
echo x > "$R/specs/004-thing/tasks.md"
echo '{"feature_directory": "specs/004-thing"}' > "$R/.specify/feature.json"
run_hook "$R"
[ "$(readlink "$R/tasks.md")" = "specs/004-thing/tasks.md" ]
test_result $? ".specify/feature.json feature_directory is linked"

# 5. the hook keeps a correct link; it does not delete and recreate it
R=$(new_repo keep-correct 005-feat)
mkdir -p "$R/specs/005-feat" && echo x > "$R/specs/005-feat/tasks.md"
(cd "$R" && ln -s specs/005-feat/tasks.md tasks.md)
BEFORE=$(stat -c %i "$R/tasks.md" 2>/dev/null || stat -f %i "$R/tasks.md")
run_hook "$R"
AFTER=$(stat -c %i "$R/tasks.md" 2>/dev/null || stat -f %i "$R/tasks.md")
[ "$BEFORE" = "$AFTER" ]
test_result $? "correct link left untouched"

# 6. no candidate found: the hook keeps an existing link that resolves
R=$(new_repo keep-when-missing 006-feat)
mkdir -p "$R/specs/elsewhere" "$R/.specify/specs" && echo x > "$R/specs/elsewhere/tasks.md"
(cd "$R" && ln -s specs/elsewhere/tasks.md tasks.md)
run_hook "$R"
[ -L "$R/tasks.md" ] && [ -r "$R/tasks.md" ]
test_result $? "existing link kept when no candidate exists"

# 7. no candidate found: the hook keeps a tracked regular tasks.md
R=$(new_repo keep-regular 007-feat)
echo "- [ ] T001 a" > "$R/tasks.md"
git -C "$R" add tasks.md && git -C "$R" commit -q -m tasks
mkdir -p "$R/specs"
run_hook "$R"
[ -f "$R/tasks.md" ] && git -C "$R" diff --quiet -- tasks.md
test_result $? "regular tasks.md kept when no candidate exists"

# 8. the hook replaces a stale link with the right one
R=$(new_repo stale-link 008-feat)
mkdir -p "$R/specs/008-feat" && echo x > "$R/specs/008-feat/tasks.md"
(cd "$R" && ln -s specs/gone/tasks.md tasks.md)
run_hook "$R"
[ "$(readlink "$R/tasks.md")" = "specs/008-feat/tasks.md" ]
test_result $? "stale link replaced"

# 9. off-switch leaves tasks.md alone
R=$(new_repo off-switch 009-feat)
mkdir -p "$R/specs/009-feat" && echo x > "$R/specs/009-feat/tasks.md"
(cd "$R" && DEVKID_NO_AUTOSYMLINK=1 "$HOOK" >/dev/null 2>&1)
[ ! -e "$R/tasks.md" ] && [ ! -L "$R/tasks.md" ]
test_result $? "DEVKID_NO_AUTOSYMLINK=1 skips linking"

echo ""
echo "Passed: $PASSED  Failed: $FAILED"
[ "$FAILED" -eq 0 ]
