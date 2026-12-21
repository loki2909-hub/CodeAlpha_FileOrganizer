"""Custom exception hierarchy for Smart File Organizer Pro."""

from __future__ import annotations


class FileOrganizerError(Exception):
    """Base exception for all Smart File Organizer Pro errors."""

    exit_code: int = 1


class ConfigurationError(FileOrganizerError):
    """Raised when organizer configuration or CLI option values are invalid."""

    exit_code = 2


class InvalidPathError(FileOrganizerError):
    """Raised when a supplied filesystem path is malformed or of the wrong type."""

    exit_code = 2


class SourceNotFoundError(InvalidPathError):
    """Raised when the source directory does not exist."""

    exit_code = 2


class PathSafetyError(InvalidPathError):
    """Raised when source/destination paths risk recursive or self-overwriting moves."""

    exit_code = 2


class DestinationError(FileOrganizerError):
    """Raised when the destination directory cannot be created or accessed."""

    exit_code = 3


class PermissionDeniedError(FileOrganizerError):
    """Raised when a required filesystem operation lacks sufficient permissions."""

    exit_code = 3


class InsufficientStorageError(FileOrganizerError):
    """Raised when available disk space is insufficient to move a file."""

    exit_code = 1


class FileMoveError(FileOrganizerError):
    """Raised when moving an individual file fails unexpectedly."""

    exit_code = 1
