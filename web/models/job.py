"""Organization job and per-file result SQLAlchemy 2.x ORM models."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from web.extensions import db
from web.models.user import utcnow

if TYPE_CHECKING:
    from web.models.user import User


class OrganizationJob(db.Model):  # type: ignore[name-defined]
    """Tracks an isolated per-user file organization workspace and execution."""

    __tablename__ = "organization_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_uuid: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="execute")
    recursive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verbose: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    extensions: Mapped[str] = mapped_column(String(255), nullable=False, default=".jpg,.jpeg")
    min_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    modified_after: Mapped[str | None] = mapped_column(String(32), nullable=True)
    modified_before: Mapped[str | None] = mapped_column(String(32), nullable=True)

    files_uploaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_scanned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_detected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_moved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_conflicts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    duration: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    report_txt_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    report_csv_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    report_json_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    output_zip_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, index=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped[User] = relationship("User", back_populates="jobs")
    file_records: Mapped[list[FileRecord]] = relationship(
        "FileRecord",
        back_populates="job",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'staged', 'preview', 'running', 'completed', "
            "'partial', 'failed', 'cancelled')",
            name="ck_jobs_status",
        ),
    )

    def __repr__(self) -> str:
        return f"<OrganizationJob uuid={self.job_uuid} status={self.status}>"


class FileRecord(db.Model):  # type: ignore[name-defined]
    """Individual file uploaded or processed within an ``OrganizationJob``."""

    __tablename__ = "file_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("organization_jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_name: Mapped[str] = mapped_column(String(255), nullable=False)
    destination_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_extension: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="uploaded", index=True)
    renamed_for_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    job: Mapped[OrganizationJob] = relationship("OrganizationJob", back_populates="file_records")

    def __repr__(self) -> str:
        return f"<FileRecord id={self.id} name={self.original_name!r} status={self.status}>"
