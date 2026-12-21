"""Shared pytest fixtures for Smart File Organizer Pro tests."""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest


def build_minimal_jpeg(tag: str = "test", payload_bytes: int = 0) -> bytes:
    """Create a small valid JFIF JPEG byte sequence."""
    data = tag.encode("utf-8") + (b"\x00" * payload_bytes)
    com_length = len(data) + 2
    return (
        b"\xff\xd8"
        b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        b"\xff\xfe" + com_length.to_bytes(2, "big") + data + b"\xff\xd9"
    )


@pytest.fixture
def workspace(tmp_path: Path) -> tuple[Path, Path]:
    """Provide isolated ``(source_dir, destination_dir)`` paths per test."""
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    source.mkdir()
    return source, destination


@pytest.fixture
def make_file() -> Callable[..., Path]:
    """Factory fixture to create files with controlled content, size, and mtime."""

    def _create(
        directory: Path,
        relative_name: str,
        *,
        content: bytes | str | None = None,
        size_bytes: int | None = None,
        mtime: datetime | None = None,
    ) -> Path:
        target = directory / relative_name
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            raw = content.encode("utf-8")
        elif content is not None:
            raw = content
        elif size_bytes is not None:
            raw = b"J" * size_bytes
        else:
            raw = build_minimal_jpeg(target.name)

        target.write_bytes(raw)
        if mtime is not None:
            ts = mtime.timestamp()
            os.utime(target, (ts, ts))
        return target

    return _create
