import os
import subprocess
import time

import pytest

import storage.cleanup as storage_cleanup
from storage.cold_files import find_cold_files
from storage.duplicate_finder import find_duplicates
from storage.junk_cleaner import get_junk_files
from storage.scanner import scan
from storage.store_utils import is_safe_path
from tests.helpers import make_client

DAY = 86400


def record(path, size=100, age_days=100.0):
    path = str(path)
    return {
        "path": path,
        "name": os.path.basename(path),
        "raw_size": size,
        "size": str(size),
        "extension": os.path.splitext(path)[1].lower(),
        "modified_time": time.time() - age_days * DAY,
    }


@pytest.fixture
def library(tmp_path, monkeypatch):
    """A scanned folder with junk, an old photo and two identical videos."""
    # pytest's tmp_path is inside AppData, which is app-managed by design.
    monkeypatch.setattr("storage.cold_files.is_app_managed_path", lambda path: False)
    monkeypatch.setattr("storage.duplicate_finder.is_app_managed_path", lambda path: False)
    monkeypatch.setattr("storage.junk_cleaner.JUNK_FOLDERS", ())

    contents = {
        "photo.jpg": b"p" * 10,
        "app.log": b"l" * 10,
        "one.mp4": b"v" * (1024 * 1024),
        "two.mp4": b"v" * (1024 * 1024),
    }
    old = time.time() - 100 * DAY
    for name, data in contents.items():
        (tmp_path / name).write_bytes(data)
        os.utime(tmp_path / name, (old, old))

    # Exercise the real rules without putting test files in the real Recycle Bin.
    def fake_recycle(path):
        os.remove(path)
        return True

    monkeypatch.setattr(storage_cleanup, "send_to_recycle_bin", fake_recycle)
    client = make_client()
    report = client.get("/scan", params={"path": str(tmp_path)}).json()
    return client, tmp_path, report


def cleanup(client, **body):
    return client.post("/cleanup", json=body)


def test_scan_report(library):
    _, _, report = library
    assert report["summary"]["total_files"] == 4 and report["summary"]["truncated"] is False
    assert [f["name"] for f in report["junk"]["junk_files"]] == ["app.log"]
    assert report["duplicates"]["count"] == 1


def test_nothing_is_deleted_by_default(library):
    client, folder, _ = library
    body = cleanup(client, type="cold").json()
    assert body["dry_run"] is True and body["total_deleted"] == 0
    assert body["preview"]["total_files"] >= 1
    assert len(list(folder.iterdir())) == 4


def test_live_cleanup_needs_confirmation_and_selection(library):
    client, folder, _ = library
    photo = str(folder / "photo.jpg")
    assert cleanup(client, type="cold", dry_run=False, paths=[photo]).status_code == 400
    assert cleanup(client, type="cold", dry_run=False, confirm=True).status_code == 400
    assert os.path.exists(photo)


def test_only_scanned_files_can_be_deleted(library):
    client, folder, _ = library
    outsider = folder / "added_later.txt"
    outsider.write_text("x")
    assert cleanup(client, type="cold", dry_run=False, confirm=True, paths=[str(outsider)]).status_code == 400
    assert outsider.exists()


def test_selected_file_is_recycled(library):
    client, folder, _ = library
    body = cleanup(client, type="junk", dry_run=False, confirm=True, paths=[str(folder / "app.log")]).json()
    assert body["total_deleted"] == 1
    assert sorted(p.name for p in folder.iterdir()) == ["one.mp4", "photo.jpg", "two.mp4"]


def test_last_duplicate_is_always_kept(library):
    client, folder, _ = library
    one, two = str(folder / "one.mp4"), str(folder / "two.mp4")
    assert cleanup(client, type="duplicates", dry_run=False, confirm=True, paths=[one, two]).status_code == 400
    assert cleanup(client, type="duplicates", dry_run=False, confirm=True, paths=[one]).json()["total_deleted"] == 1
    # The second request comes from a stale list; the survivor must still be refused.
    assert cleanup(client, type="duplicates", dry_run=False, confirm=True, paths=[two]).status_code == 400
    assert os.path.exists(two)


@pytest.mark.parametrize("folder", [".git", ".ssh", ".aws"])
def test_sensitive_folders_are_never_scanned(tmp_path, folder):
    (tmp_path / folder).mkdir()
    (tmp_path / folder / "config").write_text("secret")
    (tmp_path / "ok.txt").write_text("ok")
    assert [f["name"] for f in scan(str(tmp_path))["files"]] == ["ok.txt"]


def test_safe_path_rules():
    assert not is_safe_path("C:/Windows/System32/a.dll")
    assert not is_safe_path("C:/Program Files/App/a.exe")
    assert is_safe_path("C:/Users/me/Documents/windows/a.txt")


def test_app_managed_files_are_neither_cold_nor_duplicate():
    files = [
        record("C:/Users/me/AppData/Local/App/data.bin"),
        record("C:/Users/me/code/node_modules/x/index.js"),
        record("C:/Users/me/Documents/thesis.docx"),
    ]
    assert [f["name"] for f in find_cold_files(files, days=60)["cold_files"]] == ["thesis.docx"]
    assert find_duplicates(files[:2])["duplicates"] == []


def test_junk_rules():
    files = [
        record("C:/Users/me/Documents/cache/notes.docx"),
        record("C:/Users/me/work/report.bak"),
        record("C:/Users/me/work/fresh.tmp", age_days=0.1),
        record("C:/Users/me/work/old.tmp"),
        record("C:/Users/me/AppData/Local/Temp/setup.bin"),
    ]
    assert sorted(f["name"] for f in get_junk_files(files)["junk_files"]) == ["old.tmp", "setup.bin"]


def test_cloud_only_files_are_not_hashed():
    files = [{**record(f"C:/nowhere/{n}.bin"), "cloud_only": True} for n in "ab"]
    assert find_duplicates(files)["duplicates"] == []


def test_scan_reports_truncation(tmp_path):
    for i in range(3):
        (tmp_path / f"{i}.txt").write_text("x")
    assert scan(str(tmp_path), max_files=2)["truncated"] is True
    assert scan(str(tmp_path))["truncated"] is False


@pytest.mark.skipif(os.name != "nt", reason="Windows junctions")
def test_one_file_seen_through_links_is_not_a_duplicate(tmp_path, monkeypatch):
    """Regression: deleting the "copy" would have deleted the only file."""
    monkeypatch.setattr("storage.duplicate_finder.is_app_managed_path", lambda path: False)
    real = tmp_path / "real"
    real.mkdir()
    (real / "only.bin").write_bytes(b"x" * 100)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(tmp_path / "junction"), str(real)], check=True, capture_output=True)
    os.link(real / "only.bin", tmp_path / "hardlink.bin")

    scanned = scan(str(tmp_path))["files"]
    assert sorted(f["name"] for f in scanned) == ["hardlink.bin", "only.bin"]
    assert find_duplicates(scanned)["duplicates"] == []

    # Even if a link reached the comparison, it is recognized as the same file.
    aliases = [record(real / "only.bin"), record(tmp_path / "junction" / "only.bin")]
    assert find_duplicates(aliases)["duplicates"] == []


def test_personal_files_are_scanned_before_app_folders(tmp_path):
    for folder in ("node_modules", "zz_photos", "AppData"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "file.bin").write_text("x")
    first = scan(str(tmp_path), max_files=1)["files"][0]["path"]
    assert "zz_photos" in first
