#!/bin/sh
set -eu

for zim in /data/*.zim; do
    [ -f "$zim" ] && [ -r "$zim" ] && [ -s "$zim" ] || continue
    set -- "$@" "$zim"
done
if [ "$#" -eq 0 ]; then
    printf '%s\n' 'Nenhum arquivo .zim legível e não vazio em /data. Confira WIKI_DIR e a montagem do HD.' >&2
    exit 1
fi
exec kiwix-serve --port=8000 --nodatealiases "$@"
