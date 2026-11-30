#!/usr/bin/env bash
input=$(cat)
# avoid infinite loops: if this Stop was already triggered by the hook, let it stop
[ "$(echo "$input" | jq -r '.stop_hook_active')" = "true" ] && exit 0
[ -d tests ] || exit 0
if ! out=$(uv run pytest -q -x -m "not slow" 2>&1 | tail -25); then
  echo "Fast tests are failing. Fix them before finishing:" >&2; echo "$out" >&2
  exit 2
fi
exit 0
