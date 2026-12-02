# Directory-Based Task Manager

A command-line task manager that stores every task as its own JSON file inside a data directory. Built with the Python standard library only, plus a Bash front-end for automation.

**Author:** Pradeep Auji  |  **Course:** CS101  |  **Skills:** Python CLI, file I/O, software architecture

## Architecture

```
taskmgr-project/
├── taskmgr/
│   ├── storage.py   # TaskStore: CRUD, validation, atomic file writes
│   ├── cli.py       # argparse commands -> TaskStore calls
│   └── __main__.py  # enables `python3 -m taskmgr`
├── tests/
│   └── test_taskmgr.py   # unit, CLI and end-to-end tests (unittest)
├── task.sh          # shell automation: test, demo, backup, restore
└── data/            # created at runtime (git-ignored)
    ├── meta.json    # ID counter (IDs are never reused)
    └── tasks/
        ├── 1.json
        └── 2.json
```

Design choices:

- **One file per task** keeps data human-readable and makes a single bad file unable to corrupt the rest.
- **Atomic writes** (temp file + `os.replace`) mean a crash never leaves a half-written task.
- **Layered code**: the CLI never touches files directly; only `TaskStore` does.
- **Exit codes**: `0` success, `1` runtime error (e.g. task not found), `2` bad usage.

## Requirements

Python 3.8+ and Bash. No third-party packages.

## Usage

```bash
chmod +x task.sh        # once

./task.sh add "Finish project" -p high --due 2026-12-10 -d "CLI + tests"
./task.sh list
./task.sh list --status todo --sort priority
./task.sh show 1
./task.sh update 1 --status in-progress
./task.sh done 1
./task.sh search project
./task.sh stats
./task.sh delete 1
```

| Command  | Purpose                                             |
|----------|-----------------------------------------------------|
| `add`    | Create a task (`-p low\|medium\|high`, `--due`, `-d`) |
| `list`   | List tasks (`-s` status, `-p` priority, `--sort id\|priority\|due`) |
| `show`   | Show one task in full                               |
| `update` | Edit title, description, priority, status, due date |
| `done`   | Mark a task done                                    |
| `delete` | Remove a task                                       |
| `search` | Search titles and descriptions                      |
| `stats`  | Counts by status and priority                       |

Without the shell script: `python3 -m taskmgr list`. Data location is `./data` with `task.sh`, otherwise `$TASKMGR_DIR` or `~/.taskmgr`; override with `--dir PATH`.

## Shell automation

```bash
./task.sh test      # run the full automated test suite
./task.sh demo      # self-contained walkthrough using temporary data
./task.sh backup    # archive data into ./backups/
./task.sh restore backups/<file>.tar.gz
```

## Testing

```bash
./task.sh test
# or
python3 -m unittest discover -s tests -v
```

The suite covers creation, validation, persistence, ID handling, filtering, sorting, search, stats, corrupted-file handling, every CLI command, error exit codes, and a real subprocess run of the program.

## AI assistance

Claude was used to help draft the code structure and tests; all code was reviewed, run and understood by the author.
