#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot: the base commits BCD's overlay checks compare against (tests/host/dxmt_base.py, tests/host/fexpatch_eval.py: OVERLAY_BASE)
# are upstream DXMT's and FEX's, not in BCD's public forks (thebcd69/bcd-dxmt, bcd-fex), so `git fetch origin <base>` fails there.
# This fetches each from its upstream project into the submodule first; the checks then find it (git cat-file) and fetch nothing.
set -u
R="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"   # the checkout it runs in
base() { sed -n "s/^OVERLAY_BASE = ['\"]\([0-9a-f]\{40\}\)['\"].*/\1/p" "$1" | head -1; }
fetch() {   # submodule, upstream, commit
  [ -n "$3" ] && [ -d "$R/$1/.git" -o -f "$R/$1/.git" ] || return 0
  git -C "$R/$1" cat-file -e "$3^{commit}" 2>/dev/null && return 0
  for url in $2; do
    git -C "$R/$1" fetch -q --depth=1 "$url" "$3" 2>/dev/null && { echo "silverspot-fetch-bases: $1 $3 from $url"; return 0; }
  done
  echo "silverspot-fetch-bases: $1 $3 not found upstream" >&2
}
fetch dxmt "https://github.com/3Shain/dxmt https://github.com/willfaust/dxmt" "$(base "$R/tests/host/dxmt_base.py")"
fetch FEX "https://github.com/FEX-Emu/FEX https://github.com/willfaust/FEX" "$(base "$R/tests/host/fexpatch_eval.py")"
exit 0
