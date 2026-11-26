#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
cd "$root"
vpp=$(command -v "${1:-vpp}")
case "$vpp" in /*) ;; *) vpp="$root/$vpp" ;; esac
asset=vdbc-sdk.tar.gz
(cd dist && if command -v sha256sum >/dev/null 2>&1; then
    sha256sum -c "$asset.sha256"
else
    shasum -a 256 -c "$asset.sha256"
fi)
work=$(mktemp -d "${TMPDIR:-/tmp}/vdbc-package-test.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
tar -C "$work" -xzf "dist/$asset"
package="$work/vdbc-sdk"
cmp VERSION "$package/VERSION"
cmp distribution/VPP_REVISION "$package/VPP_REVISION"
cmp distribution/VDBC_README.md "$package/README.md"
cmp server/PROTOCOL.md "$package/PROTOCOL.md"
for module in vdb_client vdbc vdbc_exception vdbc_metadata vdbc_result; do
    cmp "driver/$module.vi" "$package/driver/$module.vi"
done
cmp examples/vdbc_application.vi "$package/examples/vdbc_application.vi"
# Compile and execute the existing regression fixture against only the extracted SDK.
mkdir "$package/tests"
cp tests/vdbc_offline.vi "$package/tests/"
cd "$package"
"$vpp" build tests/vdbc_offline.vi -o "$work/vdbc-offline"
"$work/vdbc-offline"
"$vpp" build examples/vdbc_application.vi -o "$work/vdbc-application"
test -x "$work/vdbc-application"
printf 'VDBC SDK distribution tests: PASS\n'
