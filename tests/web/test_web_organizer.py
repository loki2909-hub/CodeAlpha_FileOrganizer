"""Web tests for upload validation, dry-run, real organizing, and downloads."""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from flask import Flask
from flask.testing import FlaskClient
from tests.conftest import build_minimal_jpeg
from tests.web.conftest import get_session_csrf, login_as_user
from web.models import OrganizationJob, User


@pytest.mark.web
class TestWebOrganizer:
    def test_upload_dry_run_execute_and_download_reports_and_zip(
        self, app: Flask, client: FlaskClient, regular_user: User
    ) -> None:
        login_as_user(client)
        csrf = get_session_csrf(client, "/organizer")

        # Upload mixed valid JPG/JPEG + unrelated TXT
        upload_resp = client.post(
            "/organizer/upload",
            data={
                "csrf_token": csrf,
                "files": [
                    (io.BytesIO(build_minimal_jpeg("one")), "beach.jpg"),
                    (io.BytesIO(build_minimal_jpeg("two")), "mountain.JPG"),
                    (io.BytesIO(b"ignore me"), "notes.txt"),
                ],
            },
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert upload_resp.status_code == 201
        payload = upload_resp.get_json()
        assert payload["ok"] is True
        assert payload["files_count"] == 3
        job_uuid = payload["job_uuid"]

        # 1. Dry-run preview
        preview_resp = client.post(
            f"/organizer/jobs/{job_uuid}/run",
            data={"csrf_token": csrf, "action": "preview", "extensions": ".jpg,.jpeg"},
            follow_redirects=True,
        )
        assert preview_resp.status_code == 200
        assert b"Dry-run preview complete" in preview_resp.data

        # 2. Real execution reusing existing FileOrganizer engine
        exec_resp = client.post(
            f"/organizer/jobs/{job_uuid}/run",
            data={"csrf_token": csrf, "action": "execute", "extensions": ".jpg,.jpeg"},
            follow_redirects=True,
        )
        assert exec_resp.status_code == 200
        assert b"Organization complete" in exec_resp.data

        # 3. Download ZIP & verify only JPG/JPEG are inside
        zip_resp = client.get(f"/organizer/jobs/{job_uuid}/download/zip")
        assert zip_resp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zip_resp.data), "r") as zf:
            names = sorted(zf.namelist())
        assert names == ["beach.jpg", "mountain.JPG"]

        # 4. Download TXT, CSV, JSON reports
        txt_resp = client.get(f"/organizer/jobs/{job_uuid}/download/report/txt")
        csv_resp = client.get(f"/organizer/jobs/{job_uuid}/download/report/csv")
        json_resp = client.get(f"/organizer/jobs/{job_uuid}/download/report/json")
        assert txt_resp.status_code == 200 and b"Successfully Moved" in txt_resp.data
        assert csv_resp.status_code == 200 and b"beach.jpg" in csv_resp.data
        assert json_resp.status_code == 200
        report_obj = json.loads(json_resp.data.decode("utf-8"))
        assert report_obj["statistics"]["moved_files"] == 2

        with app.app_context():
            job = OrganizationJob.query.filter_by(job_uuid=job_uuid).first()
            assert job is not None
            assert job.status == "completed"
            assert job.files_moved == 2

    def test_zip_upload_recursive_duplicate_renaming_and_delete(
        self, client: FlaskClient, regular_user: User
    ) -> None:
        login_as_user(client)
        csrf = get_session_csrf(client, "/organizer")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("dup.jpg", build_minimal_jpeg("root"))
            zf.writestr("sub/dup.jpg", build_minimal_jpeg("sub"))
            zf.writestr("sub/readme.txt", b"stay out")
        buf.seek(0)

        upload_resp = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(buf, "batch.zip")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert upload_resp.status_code == 201
        job_uuid = upload_resp.get_json()["job_uuid"]

        client.post(
            f"/organizer/jobs/{job_uuid}/run",
            data={
                "csrf_token": csrf,
                "action": "execute",
                "extensions": ".jpg,.jpeg",
                "recursive": "on",
            },
        )
        zip_resp = client.get(f"/organizer/jobs/{job_uuid}/download/zip")
        with zipfile.ZipFile(io.BytesIO(zip_resp.data), "r") as zf:
            assert sorted(zf.namelist()) == ["dup.jpg", "dup_1.jpg"]

        # Delete job cleans up workspace
        del_resp = client.post(
            f"/organizer/jobs/{job_uuid}/delete",
            data={"csrf_token": csrf},
            follow_redirects=False,
        )
        assert del_resp.status_code == 302
        assert client.get(f"/organizer/jobs/{job_uuid}").status_code == 404

    def test_disallowed_extension_rejected_and_cancel_job(
        self, client: FlaskClient, regular_user: User
    ) -> None:
        login_as_user(client)
        csrf = get_session_csrf(client, "/organizer")

        bad = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(io.BytesIO(b"MZ..."), "malware.exe")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert bad.status_code == 400
        assert b"not allowed" in bad.data

        ok = client.post(
            "/organizer/upload",
            data={"csrf_token": csrf, "files": [(io.BytesIO(build_minimal_jpeg("c")), "x.jpg")]},
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        job_uuid = ok.get_json()["job_uuid"]
        cancel = client.post(
            f"/organizer/jobs/{job_uuid}/cancel",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert cancel.status_code == 200
        assert b"cancelled" in cancel.data

    def test_preview_preserves_filters_and_never_modifies_uploads(
        self, app: Flask, client: FlaskClient, regular_user: User
    ) -> None:
        from web.services.upload_service import get_job_workspace

        login_as_user(client)
        csrf = get_session_csrf(client, "/organizer")

        up = client.post(
            "/organizer/upload",
            data={
                "csrf_token": csrf,
                "files": [
                    (io.BytesIO(build_minimal_jpeg("tiny")), "small.jpg"),
                    (io.BytesIO(build_minimal_jpeg("big", payload_bytes=4096)), "large.jpeg"),
                    (io.BytesIO(b"keep me"), "doc.txt"),
                ],
            },
            content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert up.status_code == 201
        job_uuid = up.get_json()["job_uuid"]

        prev = client.post(
            f"/organizer/jobs/{job_uuid}/run",
            data={
                "csrf_token": csrf,
                "action": "preview",
                "extensions": ".jpg,.jpeg",
                "min_size": "2048",
                "max_size": "102400",
                "after": "2020-01-01",
                "before": "2030-12-31",
            },
            follow_redirects=True,
        )
        assert prev.status_code == 200
        html = prev.get_data(as_text=True)
        # Verify filter values persist in form after preview redirect
        assert 'value="2048"' in html
        assert 'value="102400"' in html
        assert 'value="2020-01-01"' in html
        assert 'value="2030-12-31"' in html
        assert "1 file(s) would be organized" in html

        # Dry-run MUST leave all original uploaded files untouched and no output dir
        with app.app_context():
            ws = get_job_workspace(regular_user.id, job_uuid)
            assert not (ws / "output").exists()
            assert sorted(p.name for p in (ws / "uploads").iterdir()) == [
                "doc.txt",
                "large.jpeg",
                "small.jpg",
            ]

        # Re-execute using same filters and confirm only large.jpeg is in output ZIP
        exe = client.post(
            f"/organizer/jobs/{job_uuid}/run",
            data={
                "csrf_token": csrf,
                "action": "execute",
                "extensions": ".jpg,.jpeg",
                "min_size": "2048",
                "max_size": "102400",
                "after": "2020-01-01",
                "before": "2030-12-31",
            },
            follow_redirects=True,
        )
        assert exe.status_code == 200
        zresp = client.get(f"/organizer/jobs/{job_uuid}/download/zip")
        with zipfile.ZipFile(io.BytesIO(zresp.data), "r") as zf:
            assert zf.namelist() == ["large.jpeg"]
