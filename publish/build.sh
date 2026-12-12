#!/bin/sh
# The catalog, built in Docker from a clean export of this working tree: only what git tracks or would track, so
# nothing left lying in a directory reaches a package. Agents may be named; with none, every one is built.
#
#   publish/build.sh [agent ...]
#
# In Git Bash on Windows, set MSYS_NO_PATHCONV=1 first.
set -e
cd "$(dirname "$0")/.."
# python:3.14-slim, the image of the sandbox's base python-3.14, by its digest.
X86_64=python:3.14-slim@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604
export_dir=$(mktemp -d)
trap 'rm -rf "$export_dir"' EXIT
git ls-files -co --exclude-standard -z -- . ':!catalog' | tar --null --ignore-failed-read -T - -cf - 2>/dev/null | tar -xf - -C "$export_dir"
here=$(pwd -W 2>/dev/null || pwd)
there=$(cd "$export_dir" && (pwd -W 2>/dev/null || pwd))
# Wheels fetched once are kept in a volume of their own, so building again downloads only what is new.
docker run --rm -v "$there:/src:ro" -v "$here/catalog:/out" -v decentai-agents-pip-cache:/root/.cache/pip "$X86_64" sh -c \
    "cd /src && python -m publish.build --out /out $*"
