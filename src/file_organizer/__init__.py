"""Smart File Organizer Pro — Safe, automated JPG/JPEG file organization."""

from file_organizer.config import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_EXTENSIONS,
    ExecutionSummary,
    FileOperationRecord,
    OperationStatus,
    OrganizerConfig,
)
from file_organizer.exceptions import (
    ConfigurationError,
    DestinationError,
    FileMoveError,
    FileOrganizerError,
    InsufficientStorageError,
    InvalidPathError,
    PathSafetyError,
    PermissionDeniedError,
    SourceNotFoundError,
)
from file_organizer.filters import FileFilter, FilterResult
from file_organizer.mover import MoveResult, SafeFileMover
from file_organizer.organizer import FileOrganizer
from file_organizer.reporter import ReportGenerator, format_summary_text
from file_organizer.scanner import DirectoryScanner, ScannedEntry

__version__ = APP_VERSION

__all__ = [
    "APP_NAME",
    "APP_VERSION",
    "DEFAULT_EXTENSIONS",
    "ConfigurationError",
    "DestinationError",
    "DirectoryScanner",
    "ExecutionSummary",
    "FileFilter",
    "FileMoveError",
    "FileOperationRecord",
    "FileOrganizer",
    "FileOrganizerError",
    "FilterResult",
    "InsufficientStorageError",
    "InvalidPathError",
    "MoveResult",
    "OperationStatus",
    "OrganizerConfig",
    "PathSafetyError",
    "PermissionDeniedError",
    "ReportGenerator",
    "SafeFileMover",
    "ScannedEntry",
    "SourceNotFoundError",
    "__version__",
    "format_summary_text",
]
