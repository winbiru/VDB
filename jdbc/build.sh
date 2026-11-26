#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
cd "$root"
version=$(cat VERSION)
classes=$(mktemp -d -t vdbc-jdbc.XXXXXXXX)
trap 'rm -rf "$classes"' EXIT
mkdir -p dist
javac --release 11 -Xlint:all -d "$classes" jdbc/src/main/java/vn/vdb/jdbc/*.java
jar --create --file "dist/vdbc-jdbc-$version.jar" -C "$classes" . -C jdbc/src/main/resources .
(cd dist && shasum -a 256 "vdbc-jdbc-$version.jar" > "vdbc-jdbc-$version.jar.sha256")
