# Internship Deliverables — Smart File Organizer Pro

## 1. Demo Video Script (2–3 Minutes)

1. **Intro (0:00–0:20):**  
   "Hi everyone! This is my third project for the CodeAlpha Python Programming Internship: **Smart File Organizer Pro**, built to automate Task 3 — safely finding and moving all `.jpg` and `.jpeg` files from a source folder to a destination folder."
2. **Show Folder & Sample Data (0:20–0:45):**  
   Open `sample_data/input/` showing `.jpg`, `.JPG`, `.jpeg`, `.JPEG`, a filename with spaces, a Unicode filename (`café_morning.jpg`), unrelated files (`.txt`, `.csv`, `.png`), and a nested duplicate (`archive_sub/sunset_beach.jpg`).
3. **Show Help & Dry-Run (0:45–1:15):**  
   - Run `python main.py --help`  
   - Copy `sample_data/input` to a demo folder and run with `--dry-run`  
   - Highlight that zero files were moved and the destination directory was not created.
4. **Run Core Assignment (1:15–1:45):**  
   Run `python main.py --source <demo_in> --destination <demo_out>`. Show the banner, live logs, aligned summary, that all 5 top-level JPG/JPEG files moved, and that `.txt`, `.csv`, `.png`, and `archive_sub/` stayed untouched.
5. **Show Recursive + Duplicate Handling & Reports (1:45–2:20):**  
   Run with `--recursive` on a second copy. Highlight `sunset_beach.jpg -> sunset_beach_1.jpg` (zero overwrites!). Open the generated TXT, CSV, and JSON reports in `reports/` and `logs/file_organizer.log`.
6. **Show Tests & Wrap Up (2:20–2:50):**  
   Run `pytest -q --cov=file_organizer --cov-branch` showing **93 passed**, **90.29% line coverage**, and **87.05% branch coverage**. Mention zero third-party runtime dependencies and link to GitHub.

---

## 2. LinkedIn Project Post Draft

> Excited to share my 3rd project for the **CodeAlpha Python Programming Internship** — **Smart File Organizer Pro**!
>
> For **Task 3 (Task Automation with Python Scripts)**, the core goal was automating the detection and movement of `.jpg` files from a source folder into a destination folder. Instead of writing a fragile 15-line script, I engineered a safe, modular, standard-library-only Python CLI utility:
>
> - Case-insensitive `.jpg` / `.jpeg` detection + optional custom extensions
> - Collision-safe duplicate renaming (never overwrites existing files)
> - Atomic hard-link move with `O_EXCL` cross-device copy fallback, disk-space check, and rollback on failure
> - `--dry-run` preview, `--recursive` scanning (auto-excluding nested destination folders), and `--verbose` progress
> - Optional size & date filters (`--min-size`, `--max-size`, `--after`, `--before`)
> - Rotating file logs + **TXT, CSV, and JSON** audit reports with home-path redaction
> - **93 automated pytest tests** passing (**90.29% line / 87.05% branch coverage**), clean `ruff` lint, and strict `mypy` typing
>
> Built with Python 3.14 standard library (`pathlib`, `shutil`, `argparse`, `logging`, `dataclasses`, `csv`, `json`).
>
> GitHub: https://github.com/loki2909-hub/CodeAlpha_FileOrganizer
>
> #CodeAlpha #Python #Automation #SoftwareEngineering #CLI #Testing #OpenSource

---

## 3. GitHub Repository Checklist

- [x] Repository name matches `CodeAlpha_FileOrganizer`
- [x] Clean `.gitignore` excludes `.venv/`, `__pycache__/`, `.pytest_cache/`, `.coverage`, `logs/*`, `reports/*`, and temporary output folders
- [x] No secrets, tokens, or personal data stored
- [x] Professional `README.md` with install, usage, dry-run, tests, and real sample output
- [x] Meaningful sample data included (`sample_data/input/` & `sample_data/expected_output/`)
- [x] Docs included (`ARCHITECTURE.md`, `PROJECT_REPORT.md`, `TESTING_REPORT.md`, `USER_GUIDE.md`, `INTERNSHIP_DELIVERABLES.md`)
- [ ] User creates/confirms remote repo on GitHub (`https://github.com/loki2909-hub/CodeAlpha_FileOrganizer`) and approves `git commit` + `git push`

---

## 4. CodeAlpha Submission Checklist

- [x] Official Task 3 requirement fulfilled (moves `.jpg`/`.jpeg` safely from source to destination)
- [x] Working CLI application (`python main.py ...` and `python -m file_organizer ...`)
- [x] Automated unit & integration test suite passing (`93/93`)
- [x] Actual line & branch coverage measured and documented
- [x] Sample input and expected output included
- [x] Technical documentation & user guide completed
- [ ] Record 2–3 minute demo video using the script above
- [ ] Push approved commit to GitHub
- [ ] Publish LinkedIn post tagging CodeAlpha
- [ ] Submit GitHub link and LinkedIn link via the CodeAlpha submission form

---

## 5. Viva Questions & Answers (25 Questions)

1. **What is the core objective of Smart File Organizer Pro?**  
   To automatically detect `.jpg` and `.jpeg` files in a source directory and safely move them into a destination directory without overwriting existing files or disturbing unrelated files.

2. **Why did you use only Python's standard library at runtime?**  
   For portability, zero supply-chain risk, instant setup, and because Python's stdlib (`pathlib`, `os`, `shutil`, `argparse`, `logging`, `csv`, `json`) already provides robust filesystem and CLI primitives.

3. **How do you detect JPG files regardless of extension casing?**  
   `FileFilter.matches_extension()` normalizes both configured extensions and `path.suffix.lower()` before performing an `O(1)` lookup in a `frozenset`.

4. **How do you prevent accidental overwriting when duplicate filenames exist?**  
   `SafeFileMover` checks both an in-memory set of case-normalized reserved names and existing destination files, appending `_1`, `_2`, etc. before the original suffix (preserving casing like `photo_1.JPG`).

5. **How do you avoid TOCTOU race conditions during file moves?**  
   On the same volume, it uses `os.link(src, dst)`, which fails atomically with `FileExistsError` if `dst` appears concurrently; on fallback copies, it uses `os.O_CREAT | os.O_EXCL`. On `FileExistsError`, it increments the counter and retries.

6. **How does cross-device moving work if `os.link` fails?**  
   It detects `EXDEV` / unsupported-filesystem errors, checks free space via `shutil.disk_usage()`, streams bytes with `shutil.copyfileobj()` into an `O_EXCL` file, copies timestamps/permissions via `shutil.copystat()`, verifies byte size, and only then unlinks the source.

7. **What happens if the source file is locked by another process on Windows?**  
   After `os.link` succeeds, `source_path.unlink()` raises `PermissionError`. The mover immediately rolls back by unlinking the newly created destination hard-link so no duplicate remains, and records the operation as `FAILED`.

8. **What guarantees does `--dry-run` provide?**  
   It skips `mkdir` and all file writes/links/unlinks while still running scanning, filtering, and in-memory duplicate-name reservation, showing the exact filenames a real run would produce.

9. **What happens if the destination directory is nested inside the source directory?**  
   `DirectoryScanner` checks `is_same_or_descendant()` and skips the entire destination subtree during traversal, so moved files are never re-scanned or moved twice.

10. **What happens if source and destination are identical?**  
    `OrganizerConfig.__post_init__()` normalizes and compares both paths via `os.path.normcase()` and immediately raises `PathSafetyError` (CLI exit code `2`).

11. **Why use `os.scandir()` instead of `os.listdir()` or `Path.glob()`?**  
    `os.scandir()` caches directory entry type/stat metadata from the OS syscall, making traversal faster and letting us inspect `is_symlink()` and `is_dir(follow_symlinks=False)` cleanly.

12. **How do you prevent infinite symlink recursion?**  
    Directory symlinks are skipped by default (`follow_symlinks=False`). When explicitly enabled, `DirectoryScanner` tracks visited `(st_dev, st_ino)` directory keys to break cycles.

13. **How do you handle files with spaces or Unicode characters?**  
    All operations use `pathlib.Path` and UTF-8 encoding for logs and TXT/CSV/JSON reports, with no shell string interpolation.

14. **Why separate `src/file_organizer/` from `main.py`?**  
    This follows Python's `src/` layout best practice, prevents accidental imports from the repo root during testing, keeps business logic reusable as a library, and allows `python main.py`, `python -m file_organizer`, and the `file-organizer` script to share the same CLI.

15. **What is the role of `OrganizerConfig` as a frozen dataclass?**  
    It centralizes and validates all runtime options once up front (path resolution, extension normalization, size/date bounds, identical-path check) and guarantees immutability during execution.

16. **Why implement custom exception classes?**  
    They communicate clear domain failure categories (`SourceNotFoundError`, `PathSafetyError`, `DestinationError`, `PermissionDeniedError`, `InsufficientStorageError`) and map cleanly to deterministic CLI exit codes.

17. **What CLI exit codes does the tool return?**  
    `0` for success (including dry-run/empty source), `1` for partial move failures or disk-space/runtime errors, `2` for invalid arguments or unsafe/missing paths, `3` for permission or destination creation errors, and `130` for `Ctrl+C`.

18. **How is logging configured and why rotating logs?**  
    `configure_logging()` attaches a console handler (ANSI color only when supported) and a `RotatingFileHandler` (5 MiB max, 5 backups, UTF-8) so logs remain bounded over repeated runs.

19. **Why redact the user's home directory in logs and reports?**  
    To avoid unintentionally leaking local usernames or sensitive profile paths when logs or reports are shared for debugging or internship submission.

20. **Why use a context manager (`with FileOrganizer(config) as organizer:`)?**  
    It guarantees log file handlers are flushed and closed deterministically in `__exit__`, which is especially important on Windows where open file handles lock log files.

21. **What is the difference between line coverage and branch coverage?**  
    Line coverage measures whether each executable statement ran at least once (`90.29%`). Branch coverage measures whether both True and False outcomes of every decision point ran (`87.05%`), which catches untested error or edge branches.

22. **How do you test filesystem errors like `ENOSPC` or locked files safely?**  
    Using isolated `tmp_path` directories and `unittest.mock.patch` to simulate `EXDEV`, `ENOSPC`, `PermissionError`, `FileExistsError`, and `shutil.disk_usage()` without filling a real disk or touching user files.

23. **How are date filters interpreted when a user supplies `--before 2026-12-31`?**  
    Date-only `--before` values are normalized to `23:59:59.999999` so files modified anytime during that calendar day are included.

24. **Why generate TXT, CSV, and JSON reports?**  
    TXT is immediately human-readable, CSV opens cleanly in spreadsheets/Excel for auditing, and JSON provides structured machine-readable records for automation or future `--undo` tooling.

25. **What would you add next if this tool were scaled for enterprise use?**  
    An `--undo` command powered by the JSON report, optional SHA-256 content deduplication, multi-threaded I/O for large network shares, and optional date-based subfolder sorting (`YYYY/MM/`).
