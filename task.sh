#!/usr/bin/env bash
# Shell front-end for the task manager.
#
#   ./task.sh add "Buy milk" -p high      any taskmgr command works directly
#   ./task.sh test                        run the automated test suite
#   ./task.sh demo                        run a self-contained demo (temp data)
#   ./task.sh backup                      archive all tasks into ./backups/
#   ./task.sh restore <archive.tar.gz>    restore tasks from a backup
#
# Data lives in ./data unless TASKMGR_DIR is set.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PYTHON:-python3}"
export PYTHONPATH="$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}"
export TASKMGR_DIR="${TASKMGR_DIR:-$SCRIPT_DIR/data}"

usage() {
  sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

cmd="${1:-help}"

case "$cmd" in
  help|-h|--help)
    usage
    ;;

  test)
    cd "$SCRIPT_DIR"
    "$PY" -m unittest discover -s tests -v
    ;;

  demo)
    export TASKMGR_DIR
    TASKMGR_DIR="$(mktemp -d)"
    trap 'rm -rf "$TASKMGR_DIR"' EXIT
    echo "== Demo using temporary data in $TASKMGR_DIR =="
    run() { echo; echo "\$ taskmgr $*"; "$PY" -m taskmgr "$@"; }
    run add "Finish CS101 project" -p high --due 2026-12-10 -d "Python CLI with tests"
    run add "Read chapter 4" -p low
    run add "Push repo to GitHub" -p medium --due 2026-12-08
    run list --sort priority
    run done 1
    run update 2 --status in-progress
    run search github
    run stats
    run delete 2
    run list
    ;;

  backup)
    mkdir -p "$SCRIPT_DIR/backups"
    if [ ! -d "$TASKMGR_DIR" ]; then
      echo "Nothing to back up: $TASKMGR_DIR does not exist" >&2
      exit 1
    fi
    archive="$SCRIPT_DIR/backups/tasks-$(date +%Y%m%d-%H%M%S).tar.gz"
    tar -czf "$archive" -C "$TASKMGR_DIR" .
    echo "Backup written to $archive"
    ;;

  restore)
    archive="${2:-}"
    if [ -z "$archive" ] || [ ! -f "$archive" ]; then
      echo "usage: $0 restore <archive.tar.gz>" >&2
      exit 1
    fi
    mkdir -p "$TASKMGR_DIR"
    tar -xzf "$archive" -C "$TASKMGR_DIR"
    echo "Restored $archive into $TASKMGR_DIR"
    ;;

  *)
    exec "$PY" -m taskmgr "$@"
    ;;
esac
