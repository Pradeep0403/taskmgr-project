"""Persistent, directory-based storage for tasks.

Layout on disk::

    <root>/
        meta.json        -> {"next_id": N}   (ID counter, never reused)
        tasks/
            1.json       -> one file per task
            2.json

Only the Python standard library is used. Every write is atomic
(write to a temp file, then os.replace) so a crash can never leave a
half-written task file behind.
"""

import json
import os
import tempfile
from datetime import datetime

VALID_PRIORITIES = ("low", "medium", "high")
VALID_STATUSES = ("todo", "in-progress", "done")
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


class StorageError(Exception):
    """Base class for storage problems."""


class TaskNotFoundError(StorageError):
    """Raised when a task ID does not exist."""


class ValidationError(StorageError, ValueError):
    """Raised when user-supplied task data is invalid."""


def default_root():
    """Where data lives: $TASKMGR_DIR, otherwise ~/.taskmgr."""
    return os.environ.get("TASKMGR_DIR") or os.path.join(
        os.path.expanduser("~"), ".taskmgr"
    )


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _atomic_write_json(path, data):
    directory = os.path.dirname(path)
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(tmp_path, path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def _validate_due(due):
    if due in (None, ""):
        return None
    try:
        datetime.strptime(due, "%Y-%m-%d")
    except ValueError:
        raise ValidationError("due date must look like YYYY-MM-DD, got %r" % due)
    return due


def _validate_priority(priority):
    if priority not in VALID_PRIORITIES:
        raise ValidationError(
            "priority must be one of %s, got %r"
            % (", ".join(VALID_PRIORITIES), priority)
        )
    return priority


def _validate_status(status):
    if status not in VALID_STATUSES:
        raise ValidationError(
            "status must be one of %s, got %r" % (", ".join(VALID_STATUSES), status)
        )
    return status


def _validate_title(title):
    if title is None or not str(title).strip():
        raise ValidationError("title cannot be empty")
    return str(title).strip()


class TaskStore:
    """CRUD operations over a directory of JSON task files."""

    def __init__(self, root=None):
        self.root = os.path.abspath(root or default_root())
        self.tasks_dir = os.path.join(self.root, "tasks")
        self.meta_path = os.path.join(self.root, "meta.json")
        os.makedirs(self.tasks_dir, exist_ok=True)

    # ---- internal helpers -------------------------------------------------

    def _task_path(self, task_id):
        return os.path.join(self.tasks_dir, "%d.json" % task_id)

    def _next_id(self):
        next_id = 1
        if os.path.exists(self.meta_path):
            try:
                with open(self.meta_path, encoding="utf-8") as handle:
                    next_id = int(json.load(handle)["next_id"])
            except (ValueError, KeyError, json.JSONDecodeError):
                # Meta file damaged: recover from the highest existing ID.
                existing = [t["id"] for t in self.list_tasks()]
                next_id = max(existing, default=0) + 1
        _atomic_write_json(self.meta_path, {"next_id": next_id + 1})
        return next_id

    def _read(self, path):
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    # ---- CRUD -------------------------------------------------------------

    def add(self, title, description="", priority="medium", due=None):
        """Create a task and return it."""
        task = {
            "title": _validate_title(title),
            "description": description or "",
            "priority": _validate_priority(priority),
            "status": "todo",
            "due": _validate_due(due),
            "created": _now(),
            "updated": _now(),
        }
        task["id"] = self._next_id()
        _atomic_write_json(self._task_path(task["id"]), task)
        return task

    def get(self, task_id):
        """Return one task or raise TaskNotFoundError."""
        path = self._task_path(task_id)
        if not os.path.exists(path):
            raise TaskNotFoundError("no task with id %d" % task_id)
        try:
            return self._read(path)
        except json.JSONDecodeError:
            raise StorageError("task %d is corrupted (invalid JSON)" % task_id)

    def list_tasks(self, status=None, priority=None, sort="id"):
        """Return tasks, optionally filtered and sorted.

        Unreadable files are skipped rather than crashing the whole listing.
        """
        if status is not None:
            _validate_status(status)
        if priority is not None:
            _validate_priority(priority)

        tasks = []
        for name in os.listdir(self.tasks_dir):
            if not name.endswith(".json"):
                continue
            try:
                task = self._read(os.path.join(self.tasks_dir, name))
            except (json.JSONDecodeError, OSError):
                continue
            if status is not None and task.get("status") != status:
                continue
            if priority is not None and task.get("priority") != priority:
                continue
            tasks.append(task)

        if sort == "priority":
            tasks.sort(key=lambda t: (PRIORITY_ORDER.get(t["priority"], 9), t["id"]))
        elif sort == "due":
            # Tasks without a due date go last.
            tasks.sort(key=lambda t: (t.get("due") is None, t.get("due") or "", t["id"]))
        else:
            tasks.sort(key=lambda t: t["id"])
        return tasks

    def update(self, task_id, **fields):
        """Change fields on an existing task. Unknown fields are rejected."""
        allowed = {"title", "description", "priority", "status", "due"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValidationError("cannot update field(s): %s" % ", ".join(sorted(unknown)))

        task = self.get(task_id)
        for key, value in fields.items():
            if value is None:
                continue
            if key == "title":
                value = _validate_title(value)
            elif key == "priority":
                value = _validate_priority(value)
            elif key == "status":
                value = _validate_status(value)
            elif key == "due":
                value = _validate_due(value)
            task[key] = value
        task["updated"] = _now()
        _atomic_write_json(self._task_path(task_id), task)
        return task

    def delete(self, task_id):
        """Remove a task file. Returns the deleted task."""
        task = self.get(task_id)
        os.remove(self._task_path(task_id))
        return task

    def search(self, text):
        """Case-insensitive search over title and description."""
        needle = text.lower()
        return [
            t
            for t in self.list_tasks()
            if needle in t["title"].lower() or needle in t.get("description", "").lower()
        ]

    def stats(self):
        """Counts by status and priority."""
        tasks = self.list_tasks()
        by_status = {s: 0 for s in VALID_STATUSES}
        by_priority = {p: 0 for p in VALID_PRIORITIES}
        for task in tasks:
            by_status[task["status"]] = by_status.get(task["status"], 0) + 1
            by_priority[task["priority"]] = by_priority.get(task["priority"], 0) + 1
        return {"total": len(tasks), "by_status": by_status, "by_priority": by_priority}
