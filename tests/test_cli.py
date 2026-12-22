import csv
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import requests
from conftest import FIXTURES

from aasm import __version__
from aasm.cli import main


def test_version_flag_prints_version(capsys):
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"aasm {__version__}"


def test_without_a_command_the_help_is_shown_and_the_exit_code_is_2(capsys):
    assert main([]) == 2
    out = capsys.readouterr().out
    assert out.startswith("usage: aasm") and "watch-standards" in out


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


def _network_answers(monkeypatch, status=200, body=b"", exc=None):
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
    _network_answers(monkeypatch, **answer)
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


def test_watch_standards_exit_code_is_1_on_failure(curated_copy, tmp_path, monkeypatch, capsys):
    _network_answers(monkeypatch, status=404)
    args = ["watch-standards", "--curated", str(curated_copy), "--state", str(tmp_path / "s.json"),
            "--history", str(tmp_path / "h.csv"), "--no-issues"]
    assert main(args) == 1
    assert "failed: 2" in capsys.readouterr().out  # the page of the work item and the work programme


@pytest.fixture
def repo(tmp_path, curated_ok) -> Path:
    """A repository with every data file that the commands read."""
    root = tmp_path / "repo"
    shutil.copytree(curated_ok, root / "data" / "curated")
    assert main(["derive", "--curated", str(curated_ok), "--out", str(root / "data" / "derived")]) == 0
    assert main(["fetch-eurostat", "--out", str(root / "data" / "fetched"), "--from-file",
                 str(FIXTURES / "isoc_eb_ain2.json")]) == 0
    for name in ("watch_state.json", "watch_programme.json"):
        (root / "data" / name).write_text("{}", encoding="utf-8")
    (root / "data" / "derived" / "standards_history.csv").write_text(
        "wi_ref,stage_code,observed_at\nprEN 1,20,2026-01-05\nprEN 1,40,2026-03-02\n", encoding="utf-8")
    return root


def test_report_writes_a_note_on_every_table_of_the_repository(repo):
    assert main(["report", "--root", str(repo)]) == 0
    note = (repo / "docs" / "quality.md").read_text(encoding="utf-8")
    assert note.startswith("# Quality note (")
    assert "Coverage not computed" not in note  # data/derived/coverage_by_requirement.csv
    assert "stage changes observed: 1; first observations: 1." in note  # data/derived/standards_history.csv
    assert "Adoption data: 88 rows retrieved" in note  # data/fetched/lineage.json


def test_report_counts_a_row_cut_short_instead_of_crashing_on_it(repo):
    with (repo / "data" / "curated" / "requirements.csv").open("a", encoding="utf-8") as fh:
        fh.write("R11,11\n")  # no source_url: `aasm check` reports it, `aasm report` may run without it
    assert main(["report", "--root", str(repo)]) == 0
    assert "`source_url`: 7 of 8." in (repo / "docs" / "quality.md").read_text(encoding="utf-8")


# Runs one command with every request answered from the fixtures, so it cannot reach the network
OFFLINE = """
import sys
from pathlib import Path
import requests
from aasm.cli import main

fixtures = Path(sys.argv[1])

def answer(self, method, url, **kwargs):
    resp = requests.Response()
    resp.status_code, resp.url, resp.encoding = 200, url, "utf-8"
    name = "work_programme.html" if "p=205:22:" in url else "page_a.html"
    resp._content = (fixtures / name).read_bytes()
    return resp

requests.Session.request = answer
sys.exit(main(sys.argv[2:]))
"""


@pytest.mark.parametrize("args, said", [
    (["check"], "curated tables OK"),
    (["derive"], "coverage_by_requirement: 2 rows"),
    (["fetch-eurostat", "--from-file", str(FIXTURES / "isoc_eb_ain2.json")], "88 rows"),
    (["report"], "wrote "),
    (["build"], "site written to _site"),
    (["watch-standards", "--no-issues"], "failed: 0"),
], ids=lambda value: value[0] if isinstance(value, list) else "")
def test_no_command_leaves_the_encoding_of_a_file_to_the_platform(args, said, repo):
    # Python warns when a text file is opened without an encoding, which on Windows is not UTF-8
    done = subprocess.run([sys.executable, "-X", "warn_default_encoding", "-W", "error::EncodingWarning",
                           "-c", OFFLINE, str(FIXTURES), *args], cwd=repo, capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    assert (done.returncode, done.stderr) == (0, "") and said in done.stdout, done.stderr


def test_build_writes_site(tmp_path, curated_ok):
    root = tmp_path / "repo"
    shutil.copytree(curated_ok, root / "data" / "curated")
    derived = root / "data" / "derived"
    derived.mkdir(parents=True)
    (derived / "coverage_by_requirement.csv").write_text(
        "req_id,article,title,as_of,n_deliverables,n_work_items,n_at_enquiry_or_later,n_published,n_harmonised,"
        "n_judged,status,status_with_judged\n"
        "R09,9,Risk management system,2026-10-01,1,1,1,0,0,0,in_progress,in_progress\n", encoding="utf-8")
    (derived / "timeline.csv").write_text(
        "wi_ref,title,deliverable_id,stage_code,stage_name,stage_date,target_pub_date,deadline_id,deadline_date,"
        "days_target_to_deadline,late_vs_deadline\n", encoding="utf-8")
    out = tmp_path / "site_out"
    assert main(["build", "--root", str(root), "--out", str(out)]) == 0
    assert (out / "index.html").exists()
