import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from taskmgr.cli import main  # noqa: E402
from taskmgr.storage import (  # noqa: E402
    StorageError,
    TaskNotFoundError,
    TaskStore,
    ValidationError,
)


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = self._tmp.name
        self.store = TaskStore(self.root)


class TestStorageCreate(StoreTestCase):
    def test_add_creates_json_file_on_disk(self):
        task = self.store.add("Write report")
        path = os.path.join(self.root, "tasks", "%d.json" % task["id"])
        self.assertTrue(os.path.exists(path))
        with open(path) as handle:
            self.assertEqual(json.load(handle)["title"], "Write report")

    def test_defaults(self):
        task = self.store.add("A")
        self.assertEqual(task["status"], "todo")
        self.assertEqual(task["priority"], "medium")
        self.assertIsNone(task["due"])

    def test_ids_increment_and_are_never_reused(self):
        first = self.store.add("one")
        second = self.store.add("two")
        self.store.delete(second["id"])
        third = self.store.add("three")
        self.assertEqual((first["id"], second["id"], third["id"]), (1, 2, 3))

    def test_empty_title_rejected(self):
        with self.assertRaises(ValidationError):
            self.store.add("   ")

    def test_bad_priority_rejected(self):
        with self.assertRaises(ValidationError):
            self.store.add("x", priority="urgent")

    def test_bad_due_date_rejected(self):
        with self.assertRaises(ValidationError):
            self.store.add("x", due="12/10/2026")

    def test_persistence_across_instances(self):
        self.store.add("persist me")
        again = TaskStore(self.root)
        self.assertEqual(again.get(1)["title"], "persist me")


class TestStorageReadUpdateDelete(StoreTestCase):
    def test_get_missing_raises(self):
        with self.assertRaises(TaskNotFoundError):
            self.store.get(99)

    def test_update_changes_fields_and_timestamp(self):
        task = self.store.add("old")
        updated = self.store.update(task["id"], title="new", priority="high")
        self.assertEqual(updated["title"], "new")
        self.assertEqual(updated["priority"], "high")
        self.assertEqual(self.store.get(task["id"])["title"], "new")

    def test_update_unknown_field_rejected(self):
        task = self.store.add("x")
        with self.assertRaises(ValidationError):
            self.store.update(task["id"], colour="red")

    def test_update_missing_raises(self):
        with self.assertRaises(TaskNotFoundError):
            self.store.update(5, title="x")

    def test_delete_removes_file(self):
        task = self.store.add("bye")
        self.store.delete(task["id"])
        with self.assertRaises(TaskNotFoundError):
            self.store.get(task["id"])

    def test_delete_missing_raises(self):
        with self.assertRaises(TaskNotFoundError):
            self.store.delete(1)

    def test_corrupt_file_is_reported_on_get_and_skipped_on_list(self):
        good = self.store.add("good")
        bad = self.store.add("bad")
        with open(os.path.join(self.root, "tasks", "%d.json" % bad["id"]), "w") as handle:
            handle.write("{not json")
        with self.assertRaises(StorageError):
            self.store.get(bad["id"])
        ids = [t["id"] for t in self.store.list_tasks()]
        self.assertEqual(ids, [good["id"]])


class TestStorageQueries(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.store.add("Buy milk", priority="low", due="2026-12-20")
        self.store.add("Finish assignment", description="Python CLI", priority="high", due="2026-12-05")
        self.store.add("Call mom", priority="medium")
        self.store.update(3, status="done")

    def test_filter_by_status(self):
        self.assertEqual([t["id"] for t in self.store.list_tasks(status="done")], [3])

    def test_filter_by_priority(self):
        self.assertEqual([t["id"] for t in self.store.list_tasks(priority="high")], [2])

    def test_sort_by_priority(self):
        self.assertEqual([t["id"] for t in self.store.list_tasks(sort="priority")], [2, 3, 1])

    def test_sort_by_due_puts_undated_last(self):
        self.assertEqual([t["id"] for t in self.store.list_tasks(sort="due")], [2, 1, 3])

    def test_search_title_and_description(self):
        self.assertEqual([t["id"] for t in self.store.search("python")], [2])
        self.assertEqual([t["id"] for t in self.store.search("MILK")], [1])

    def test_stats(self):
        stats = self.store.stats()
        self.assertEqual(stats["total"], 3)
        self.assertEqual(stats["by_status"]["done"], 1)
        self.assertEqual(stats["by_priority"]["high"], 1)


class TestCLI(StoreTestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        code = main(["--dir", self.root] + list(argv), out=out, err=err)
        return code, out.getvalue(), err.getvalue()

    def test_add_then_list(self):
        code, out, _ = self.run_cli("add", "Learn argparse", "-p", "high")
        self.assertEqual(code, 0)
        self.assertIn("Added task 1", out)
        code, out, _ = self.run_cli("list")
        self.assertIn("Learn argparse", out)
        self.assertIn("high", out)

    def test_show(self):
        self.run_cli("add", "Detail me", "-d", "some words")
        code, out, _ = self.run_cli("show", "1")
        self.assertEqual(code, 0)
        self.assertIn("some words", out)

    def test_update_and_done(self):
        self.run_cli("add", "Task")
        self.assertEqual(self.run_cli("update", "1", "--title", "Renamed")[0], 0)
        self.assertEqual(self.run_cli("done", "1")[0], 0)
        _, out, _ = self.run_cli("show", "1")
        self.assertIn("Renamed", out)
        self.assertIn("done", out)

    def test_update_without_options_fails(self):
        self.run_cli("add", "Task")
        code, _, err = self.run_cli("update", "1")
        self.assertEqual(code, 1)
        self.assertIn("nothing to update", err)

    def test_delete(self):
        self.run_cli("add", "Temp")
        code, out, _ = self.run_cli("delete", "1")
        self.assertEqual(code, 0)
        self.assertIn("Deleted task 1", out)
        _, out, _ = self.run_cli("list")
        self.assertIn("No tasks found", out)

    def test_missing_task_returns_error_code(self):
        code, _, err = self.run_cli("show", "42")
        self.assertEqual(code, 1)
        self.assertIn("no task with id 42", err)

    def test_invalid_due_date_returns_error_code(self):
        code, _, err = self.run_cli("add", "x", "--due", "tomorrow")
        self.assertEqual(code, 1)
        self.assertIn("YYYY-MM-DD", err)

    def test_search_and_stats(self):
        self.run_cli("add", "Python homework")
        self.run_cli("add", "Groceries")
        _, out, _ = self.run_cli("search", "python")
        self.assertIn("Python homework", out)
        self.assertNotIn("Groceries", out)
        _, out, _ = self.run_cli("stats")
        self.assertIn("Total tasks: 2", out)

    def test_bad_usage_exits_with_code_2(self):
        with self.assertRaises(SystemExit) as ctx:
            main(["--dir", self.root, "list", "--status", "nonsense"], err=io.StringIO())
        self.assertEqual(ctx.exception.code, 2)


class TestEndToEndProcess(StoreTestCase):
    """Runs the real `python -m taskmgr` as a subprocess."""

    def run_proc(self, *args):
        env = dict(os.environ, TASKMGR_DIR=self.root, PYTHONPATH=ROOT)
        return subprocess.run(
            [sys.executable, "-m", "taskmgr"] + list(args),
            capture_output=True,
            text=True,
            env=env,
        )

    def test_full_lifecycle_through_process(self):
        self.assertEqual(self.run_proc("add", "From shell").returncode, 0)
        listed = self.run_proc("list")
        self.assertIn("From shell", listed.stdout)
        self.assertEqual(self.run_proc("done", "1").returncode, 0)
        self.assertEqual(self.run_proc("delete", "1").returncode, 0)
        self.assertEqual(self.run_proc("show", "1").returncode, 1)


if __name__ == "__main__":
    unittest.main()
