#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
cd "$root"
version=$(cat VERSION)
revision=$(cat distribution/VPP_REVISION)
printf '%s\n' "$version" | grep -Eq '^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$'
printf '%s\n' "$revision" | grep -Eq '^[0-9a-f]{40}$'
work=$(mktemp -d "${TMPDIR:-/tmp}/vdbc-release.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
name=vdbc-sdk
package="$work/$name"
mkdir -p "$package/driver" "$package/examples" dist
cp VERSION distribution/VPP_REVISION "$package/"
cp distribution/VDBC_README.md "$package/README.md"
cp server/PROTOCOL.md "$package/"
cp driver/vdb_client.vi driver/vdbc.vi driver/vdbc_exception.vi \
    driver/vdbc_metadata.vi driver/vdbc_result.vi "$package/driver/"
cp examples/vdbc_application.vi "$package/examples/"
COPYFILE_DISABLE=1 tar -C "$work" -czf "$work/$name.tar.gz" "$name"
(cd "$work" && if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$name.tar.gz"
else
    shasum -a 256 "$name.tar.gz"
fi > "$name.tar.gz.sha256")
mv "$work/$name.tar.gz" "$work/$name.tar.gz.sha256" dist/
printf 'VDBC release %s: dist/%s.tar.gz\n' "$version" "$name"
