import csv
import shutil
from pathlib import Path

import pytest
import requests

from aasm import __version__
from aasm.cli import main


def test_version_flag_prints_version(capsys):
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"aasm {__version__}"


def test_check_command_exit_code(curated_ok, curated_copy, capsys):
    assert main(["check", "--curated", str(curated_ok)]) == 0
    (curated_copy / "deadlines.csv").unlink()
    assert main(["check", "--curated", str(curated_copy)]) == 1
    assert "deadlines.csv: missing" in capsys.readouterr().out


def test_fetch_eurostat_offline(tmp_path):
    fixture = Path(__file__).parent / "fixtures" / "isoc_eb_ain2.json"
    assert main(["fetch-eurostat", "--out", str(tmp_path), "--from-file", str(fixture)]) == 0
    assert (tmp_path / "lineage.json").exists()
    with (tmp_path / "adoption.csv").open(encoding="utf-8", newline="") as fh:
        assert {r["geo"] for r in csv.DictReader(fh)} == {"EU27_2020", "IT"}  # those of the file, not GEOS


def _eurostat_answers(monkeypatch, status=200, body=b"", exc=None):
    """Replace the network under `requests`, so the real call and its status check run."""
    def request(self, method, url, **kwargs):
        if exc:
            raise exc
        resp = requests.Response()
        resp.status_code, resp._content, resp.url = status, body, url
        return resp

    monkeypatch.setattr(requests.Session, "request", request)


@pytest.mark.parametrize("answer, said", [
    ({"exc": requests.ConnectionError("name not resolved")}, "name not resolved"),
    ({"status": 503}, "503"),
    ({"body": b"<html>maintenance</html>"}, "not JSON"),
    ({"body": b'{"error": [{"status": 400, "label": "Invalid geo"}]}'}, "Invalid geo"),
    ({"body": b"[]"}, "not the expected dataset"),
])
def test_fetch_eurostat_says_what_went_wrong_and_writes_nothing(answer, said, tmp_path, monkeypatch, capsys):
    _eurostat_answers(monkeypatch, **answer)
    assert main(["fetch-eurostat", "--out", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("fetch-eurostat: ") and said in err
    assert list(tmp_path.iterdir()) == []


def test_fetch_eurostat_says_that_the_saved_file_is_not_there(tmp_path, capsys):
    args = ["fetch-eurostat", "--out", str(tmp_path), "--from-file", str(tmp_path / "absent.json")]
    assert main(args) == 1
    err = capsys.readouterr().err
    assert err.startswith("fetch-eurostat: ") and "absent.json" in err


def test_derive_writes_two_files(curated_ok, tmp_path):
    args = ["derive", "--curated", str(curated_ok), "--out", str(tmp_path), "--as-of", "2026-10-01"]
    assert main(args) == 0
    assert (tmp_path / "coverage_by_requirement.csv").exists() and (tmp_path / "timeline.csv").exists()


def test_watch_standards_exit_code_is_1_on_failure(curated_copy, tmp_path, monkeypatch):
    import aasm.watch as watch

    class Gone:
        status_code = 404
        text = ""

        def raise_for_status(self):
            raise RuntimeError("HTTP 404")

    monkeypatch.setattr(watch.requests, "get", lambda url, timeout: Gone())
    monkeypatch.setattr(watch, "_notify_with_gh", lambda item: None)
    args = ["watch-standards", "--curated", str(curated_copy), "--state", str(tmp_path / "s.json"),
            "--history", str(tmp_path / "h.csv")]
    assert main(args) == 1


def test_build_writes_site(tmp_path, curated_ok):
    root = tmp_path / "repo"
    shutil.copytree(curated_ok, root / "data" / "curated")
    derived = root / "data" / "derived"
    derived.mkdir(parents=True)
    (derived / "coverage_by_requirement.csv").write_text(
        "req_id,article,title,as_of,n_deliverables,n_work_items,n_at_enquiry_or_later,n_published,n_harmonised,"
        "n_judged,status,status_with_judged\n"
        "R09,9,Risk management system,2026-10-01,1,1,1,0,0,0,in_progress,in_progress\n")
    (derived / "timeline.csv").write_text(
        "wi_ref,title,deliverable_id,stage_code,stage_name,stage_date,target_pub_date,deadline_id,deadline_date,"
        "days_target_to_deadline,late_vs_deadline\n")
    out = tmp_path / "site_out"
    assert main(["build", "--root", str(root), "--out", str(out)]) == 0
    assert (out / "index.html").exists()
