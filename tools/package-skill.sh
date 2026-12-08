#!/bin/sh
# Builds dist/<skill>-<version>.zip: the skill folder as Agensi and agents take it
# (SKILL.md at the top level of the folder), with the licence inside.
#
#   tools/package-skill.sh <skill-folder>
#
# The version is the first "## <semver>" heading in the skill's CHANGELOG.md.
# Free skills get the repo's MIT LICENSE copied in; paid skills must already
# carry their own LICENSE.txt, and packaging refuses if it still says DRAFT.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
name=${1:?usage: tools/package-skill.sh <skill-folder>}
name=${name%/}
dir="$root/$name"
[ -f "$dir/SKILL.md" ] || { echo "no SKILL.md in $dir" >&2; exit 2; }
version=$(sed -n 's/^## \[\{0,1\}\([0-9][0-9.]*\)\]\{0,1\}.*/\1/p' "$dir/CHANGELOG.md" | head -n1)
[ -n "$version" ] || { echo "no version heading in $name/CHANGELOG.md" >&2; exit 2; }
if [ -f "$dir/LICENSE.txt" ]; then
  if grep -q DRAFT "$dir/LICENSE.txt"; then echo "$name/LICENSE.txt is still a DRAFT" >&2; exit 2; fi
elif [ ! -f "$root/LICENSE" ]; then
  echo "no licence for $name" >&2; exit 2
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R "$dir" "$work/$name"
[ -f "$dir/LICENSE.txt" ] || cp "$root/LICENSE" "$work/$name/LICENSE"
find "$work/$name" \( -name '.DS_Store' -o -name '__pycache__' -o -name 'node_modules' -o -name large \) -prune -exec rm -rf {} +
mkdir -p "$root/dist"
out="$root/dist/$name-$version.zip"
rm -f "$out"
(cd "$work" && zip -qrX "$out" "$name")
shasum -a 256 "$out"
