"""Command-line interface for the directory-based task manager."""

import argparse
import sys

from .storage import (
    VALID_PRIORITIES,
    VALID_STATUSES,
    StorageError,
    TaskStore,
)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="taskmgr",
        description="Directory-based task manager. Each task is a JSON file on disk.",
    )
    parser.add_argument(
        "--dir",
        help="data directory (default: $TASKMGR_DIR or ~/.taskmgr)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="create a task")
    add.add_argument("title")
    add.add_argument("-d", "--description", default="")
    add.add_argument("-p", "--priority", choices=VALID_PRIORITIES, default="medium")
    add.add_argument("--due", help="due date as YYYY-MM-DD")

    lst = sub.add_parser("list", help="list tasks")
    lst.add_argument("-s", "--status", choices=VALID_STATUSES)
    lst.add_argument("-p", "--priority", choices=VALID_PRIORITIES)
    lst.add_argument("--sort", choices=("id", "priority", "due"), default="id")

    show = sub.add_parser("show", help="show one task in detail")
    show.add_argument("id", type=int)

    upd = sub.add_parser("update", help="edit a task")
    upd.add_argument("id", type=int)
    upd.add_argument("--title")
    upd.add_argument("-d", "--description")
    upd.add_argument("-p", "--priority", choices=VALID_PRIORITIES)
    upd.add_argument("-s", "--status", choices=VALID_STATUSES)
    upd.add_argument("--due", help="due date as YYYY-MM-DD")

    done = sub.add_parser("done", help="mark a task as done")
    done.add_argument("id", type=int)

    delete = sub.add_parser("delete", help="delete a task")
    delete.add_argument("id", type=int)

    search = sub.add_parser("search", help="search titles and descriptions")
    search.add_argument("text")

    sub.add_parser("stats", help="show counts by status and priority")
    return parser


def _print_table(tasks, out):
    if not tasks:
        print("No tasks found.", file=out)
        return
    header = "%-4s %-12s %-8s %-11s %s" % ("ID", "STATUS", "PRIORITY", "DUE", "TITLE")
    print(header, file=out)
    print("-" * len(header), file=out)
    for t in tasks:
        print(
            "%-4d %-12s %-8s %-11s %s"
            % (t["id"], t["status"], t["priority"], t.get("due") or "-", t["title"]),
            file=out,
        )


def _print_task(task, out):
    print("ID:          %d" % task["id"], file=out)
    print("Title:       %s" % task["title"], file=out)
    print("Status:      %s" % task["status"], file=out)
    print("Priority:    %s" % task["priority"], file=out)
    print("Due:         %s" % (task.get("due") or "-"), file=out)
    print("Description: %s" % (task.get("description") or "-"), file=out)
    print("Created:     %s" % task["created"], file=out)
    print("Updated:     %s" % task["updated"], file=out)


def run(args, store, out):
    """Execute a parsed command. Raises StorageError on failure."""
    cmd = args.command
    if cmd == "add":
        task = store.add(args.title, args.description, args.priority, args.due)
        print("Added task %d: %s" % (task["id"], task["title"]), file=out)
    elif cmd == "list":
        _print_table(store.list_tasks(args.status, args.priority, args.sort), out)
    elif cmd == "show":
        _print_task(store.get(args.id), out)
    elif cmd == "update":
        fields = {
            "title": args.title,
            "description": args.description,
            "priority": args.priority,
            "status": args.status,
            "due": args.due,
        }
        if all(v is None for v in fields.values()):
            raise StorageError("nothing to update: pass at least one option")
        task = store.update(args.id, **fields)
        print("Updated task %d" % task["id"], file=out)
    elif cmd == "done":
        task = store.update(args.id, status="done")
        print("Task %d marked done" % task["id"], file=out)
    elif cmd == "delete":
        task = store.delete(args.id)
        print("Deleted task %d: %s" % (task["id"], task["title"]), file=out)
    elif cmd == "search":
        _print_table(store.search(args.text), out)
    elif cmd == "stats":
        stats = store.stats()
        print("Total tasks: %d" % stats["total"], file=out)
        for status, count in stats["by_status"].items():
            print("  %-12s %d" % (status, count), file=out)
        print("By priority:", file=out)
        for priority, count in stats["by_priority"].items():
            print("  %-12s %d" % (priority, count), file=out)


def main(argv=None, out=None, err=None):
    """Entry point. Returns a process exit code (0 ok, 1 error, 2 bad usage)."""
    out = out or sys.stdout
    err = err or sys.stderr
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        store = TaskStore(args.dir)
        run(args, store, out)
    except StorageError as exc:
        print("error: %s" % exc, file=err)
        return 1
    return 0
