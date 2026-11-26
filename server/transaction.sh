#!/bin/sh
# Session transactions for VDB Wire Protocol. A private catalog is published
# only after a byte-for-byte optimistic concurrency check under the VDB lock.
set -eu

action=${1:-}
catalog=${2:-}
stage=${3:-}
case "$catalog" in /*) ;; *) exit 2 ;; esac
dir=$(CDPATH= cd -- "$(dirname -- "$catalog")" && pwd -P)
catalog="$dir/$(basename -- "$catalog")"
lock="$catalog.lock"

if [ "$action" != begin ]; then
    case "$stage" in "$dir"/.vdb-tx.*) ;; *) exit 2 ;; esac
    [ -d "$stage" ] && [ ! -L "$stage" ] || exit 2
    [ -f "$stage/base.json" ] && [ ! -L "$stage/base.json" ] || exit 2
fi

umask 077
case "$action" in
    begin)
        [ -f "$catalog" ] && [ ! -L "$catalog" ] || exit 2
        if ! mkdir "$lock" 2>/dev/null; then
            echo 'VDB: catalog đang bị khóa' >&2
            exit 4
        fi
        trap 'rmdir -- "$lock"' EXIT
        stage=$(mktemp -d "$dir/.vdb-tx.XXXXXXXX")
        trap 'rm -rf -- "$stage"; rmdir -- "$lock"' EXIT
        cp -- "$catalog" "$stage/base.json"
        cp -- "$stage/base.json" "$stage/catalog.json"
        printf '%s\n' "$stage"
        trap 'rmdir -- "$lock"' EXIT
        ;;
    commit)
        # The stage is always discarded after an attempted commit.
        trap 'rm -rf -- "$stage"' EXIT
        [ -f "$stage/catalog.json" ] && [ ! -L "$stage/catalog.json" ] || exit 2
        if ! mkdir "$lock" 2>/dev/null; then
            echo 'VDB: catalog đang bị khóa' >&2
            exit 4
        fi
        trap 'rmdir -- "$lock"; rm -rf -- "$stage"' EXIT
        if [ ! -f "$catalog" ] || [ -L "$catalog" ] ||
           ! cmp -s -- "$catalog" "$stage/base.json"; then
            echo 'VDB: TRANSACTION_CONFLICT — catalog đã thay đổi' >&2
            exit 3
        fi
        if ! cmp -s -- "$stage/base.json" "$stage/catalog.json"; then
            mv -f -- "$stage/catalog.json" "$catalog"
        fi
        ;;
    rollback)
        rm -rf -- "$stage"
        ;;
    *) exit 2 ;;
esac
