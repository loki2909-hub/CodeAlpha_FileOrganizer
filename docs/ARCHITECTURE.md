# Architecture — Smart File Organizer Pro

## 1. Design Philosophy

Smart File Organizer Pro follows a modular, layered architecture using only the **Python Standard Library** at runtime (`pathlib`, `os`, `shutil`, `argparse`, `logging`, `csv`, `json`, `dataclasses`, `enum`, `datetime`).

Key principles:
- **Separation of concerns**: Business logic (`organizer`, `scanner`, `filters`, `mover`) is completely decoupled from CLI presentation (`cli`) and reporting (`reporter`).
- **Safety by default**: Dry-run never touches disk; real moves never overwrite existing files; destination trees nested inside source are automatically excluded; directory symlinks are not followed recursively by default.
- **Zero hidden failures**: Individual file errors are logged, captured in `FileOperationRecord` entries, written to reports, and reflected via non-zero exit codes.
- **Privacy hygiene**: User home directory prefixes are redacted (`~`) in logs and generated reports.

## 2. Module Map

```text
src/file_organizer/
├── exceptions.py   Custom exception hierarchy with mapped CLI exit codes
├── config.py       Frozen dataclasses, Enums, path/size/date parsers & redaction
├── filters.py      Extension, byte-size, and modification-date filter engine
├── scanner.py      Safe os.scandir traversal with symlink & cycle guards
├── mover.py        Atomic hard-link + O_EXCL copy fallback & rollback engine
├── logger.py       Console (optional ANSI color) & RotatingFileHandler setup
├── reporter.py     Human-readable summary formatter & TXT/CSV/JSON writers
├── organizer.py    Context-managed orchestrator uniting the full pipeline
├── cli.py          Argparse CLI, banner, progress callback & exit-code mapping
├── __main__.py     Enables `python -m file_organizer`
└── __init__.py     Public package API exports
```

## 3. Execution Pipeline

```mermaid
flowchart TD
    A["CLI (cli.py / main.py)"] --> B["Parse & Validate OrganizerConfig"]
    B --> C["FileOrganizer Context Manager"]
    C --> D["Validate Source (DirectoryScanner)"]
    D --> E["Validate / Create Destination (SafeFileMover)"]
    E --> F["Iterate Entries via os.scandir"]
    F --> G{"Symlink or Error?"}
    G -->|Yes| H["Track Skip or Failed Record"]
    G -->|No| I["Evaluate FileFilter (ext, size, mtime)"]
    I -->|Excluded| H
    I -->|Accepted| J{"Dry-Run Mode?"}
    J -->|Yes| K["Reserve Unique Name in Memory"]
    J -->|No| L["Atomic Move: os.link+unlink or O_EXCL copy+verify+unlink"]
    K --> M["Append FileOperationRecord & Update Summary"]
    L --> M
    H --> N{"More Entries?"}
    M --> N
    N -->|Yes| F
    N -->|No| O["Generate TXT / CSV / JSON Reports"]
    O --> P["Close Log Handlers & Return Exit Code"]
```

## 4. Safe File Movement Strategy

`SafeFileMover` guarantees no file is ever silently overwritten or lost:

1. **Unique name resolution**: Checks both in-memory `_reserved_names` (case-normalized on Windows) and existing destination entries. Conflicts produce `<stem>_1<suffix>`, `<stem>_2<suffix>`, etc., preserving original extension casing.
2. **Primary fast path (`os.link` + `unlink`)**:
   - Hard-linking fails atomically with `FileExistsError` if a concurrent process creates the target first (preventing TOCTOU overwrites).
   - Preserves contents and metadata without duplicating disk I/O.
   - If `source.unlink()` fails (for example, a file locked on Windows), the new hard-link is rolled back immediately so no duplicate remains.
3. **Cross-device / fallback path (`O_EXCL` copy + verify + `unlink`)**:
   - Triggered when `os.link` returns `EXDEV`, `EPERM`, `ENOSYS`, `ENOTSUP`, or Windows equivalents.
   - Checks free space via `shutil.disk_usage()` before writing.
   - Opens target with `os.O_CREAT | os.O_EXCL` to guarantee no overwrite.
   - Streams bytes with `shutil.copyfileobj()`, copies metadata with `shutil.copystat()`, verifies copied byte size, and only then removes the source file.
   - Any failure triggers rollback cleanup of the partial destination file.

## 5. Exception Hierarchy & Exit Codes

| Exception | Base | Exit Code | Cause |
| --- | --- | --- | --- |
| `FileOrganizerError` | `Exception` | `1` | Generic application error |
| `InsufficientStorageError` | `FileOrganizerError` | `1` | Free disk space < required file size |
| `FileMoveError` | `FileOrganizerError` | `1` | Size mismatch or unexpected move failure |
| `ConfigurationError` | `FileOrganizerError` | `2` | Invalid flags, sizes, dates, extensions |
| `InvalidPathError` | `FileOrganizerError` | `2` | Empty/null path or source is not a dir |
| `SourceNotFoundError` | `InvalidPathError` | `2` | Source directory does not exist |
| `PathSafetyError` | `InvalidPathError` | `2` | Source equals destination or self-move |
| `DestinationError` | `FileOrganizerError` | `3` | Destination is a file or mkdir failed |
| `PermissionDeniedError` | `FileOrganizerError` | `3` | Read/write access denied |
| Partial runtime failure | — | `1` | One or more individual files failed |
| `KeyboardInterrupt` | — | `130` | Cancelled by user |

## 6. Traversal & Recursion Guards

- Uses `os.scandir()` with `follow_symlinks=False` by default.
- Excludes the destination directory subtree automatically when destination is nested inside source (e.g., `photos/` -> `photos/organized/`).
- Tracks visited directory keys `(st_dev, st_ino)` to avoid infinite loops when `--follow-symlinks` is explicitly enabled.
- Tracks seen file keys `(st_dev, st_ino)` so the same file is never processed twice.
