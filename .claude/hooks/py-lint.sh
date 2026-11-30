#!/usr/bin/env bash
f=$(jq -r '.tool_input.file_path // empty')
case "$f" in
  *.py)
    uv run ruff format "$f" >/dev/null 2>&1
    if ! out=$(uv run ruff check --fix "$f" 2>&1); then
      echo "ruff found issues in $f:" >&2; echo "$out" >&2
      exit 2   # exit 2 feeds the errors back to Claude
    fi ;;
esac
exit 0
