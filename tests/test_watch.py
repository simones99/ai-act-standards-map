import csv
import json
from datetime import date
from pathlib import Path

from aasm.watch import append_history, fingerprint, names_work_item, open_issue, references_on_page, run

PAGE = (Path(__file__).parent / "fixtures" / "page_a.html").read_text(encoding="utf-8")


def test_fingerprint_ignores_scripts_and_whitespace():
    a = fingerprint(PAGE)
    b = fingerprint(PAGE.replace("Date.now()", "Date.now()+1").replace("<p>", "<p>\n   "))
    assert a == b and len(a) == 64


def test_fingerprint_changes_when_visible_text_changes():
    assert fingerprint(PAGE) != fingerprint(PAGE.replace("40.20 Enquiry", "50.20 Approval"))


def test_append_history_adds_only_changed_stages(tmp_path):
    hist = tmp_path / "standards_history.csv"
    std = [{"wi_ref": "prEN 1", "stage_code": "40"}, {"wi_ref": "prEN 2", "stage_code": "20"}]
    assert append_history(hist, std, date(2026, 10, 1)) == 2
    assert append_history(hist, std, date(2026, 10, 8)) == 0
    std[0]["stage_code"] = "50"
    assert append_history(hist, std, date(2026, 10, 15)) == 1
    rows = list(csv.DictReader(hist.open(encoding="utf-8")))
    assert [(r["wi_ref"], r["stage_code"], r["observed_at"]) for r in rows] == [
        ("prEN 1", "40", "2026-10-01"), ("prEN 2", "20", "2026-10-01"), ("prEN 1", "50", "2026-10-15")]


class Resp:
    def __init__(self, text, status=200, url=None):
        self.text, self.status_code = text, status
        if url is not None:
            self.url = url

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_run_records_state_and_reports_changes(curated_ok, tmp_path):
    state, hist = tmp_path / "state.json", tmp_path / "hist.csv"
    notes = []
    first = run(curated_ok, state, hist, date(2026, 10, 1),
                get=lambda url, timeout: Resp(PAGE), notify=notes.append)
    assert first.changed == [] and first.failed == [] and first.appended == 1
    assert json.loads(state.read_text(encoding="utf-8"))["prEN 1"]["sha256"] == fingerprint(PAGE)
    second = run(curated_ok, state, hist, date(2026, 10, 8),
                 get=lambda url, timeout: Resp(PAGE.replace("40.20", "50.20")), notify=notes.append)
    assert second.changed == ["prEN 1"]
    assert len(notes) == 1 and "prEN 1" in notes[0][0]


def test_run_does_not_report_a_page_where_only_the_dashes_changed(curated_ok, tmp_path):
    notes = []
    before = PAGE.replace("</body>", "<p>AI \u2013 Part 1</p></body>")
    assert before != PAGE
    for day, page in ((1, before), (8, before.replace("\u2013", "-"))):
        res = run(curated_ok, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, day),
                  get=lambda url, timeout, page=page: Resp(page), notify=notes.append)
    assert res.changed == [] and res.failed == [] and notes == []


def test_run_keeps_going_after_a_failure_and_notifies_once(curated_copy, tmp_path):
    p = curated_copy / "standards.csv"
    p.write_text(p.read_text(encoding="utf-8")
                 + "prEN 2,Other,D01,20,2026-01-01,,false,,https://standards.cencenelec.eu/x/2,2026-10-01,\n",
                 encoding="utf-8")
    notes = []

    def get(url, timeout):
        return Resp("gone", 404) if url.endswith("/2") else Resp(PAGE)

    res = run(curated_copy, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, 1),
              get=get, notify=notes.append)
    assert res.failed == ["prEN 2"] and res.changed == []
    assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8")).keys() == {"prEN 1"}
    assert len(notes) == 1 and "failed" in notes[0][0].lower()


def test_open_issue_calls_gh(tmp_path):
    calls = []
    open_issue("Title", "Body", run=lambda cmd, check: calls.append(cmd))
    assert calls[0][:3] == ["gh", "issue", "create"] and "--title" in calls[0] and "Title" in calls[0]


def test_run_marks_changed_host_as_failed(curated_ok, tmp_path):
    notes = []
    res = run(curated_ok, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, 1),
              get=lambda url, timeout: Resp(PAGE, 200, url="https://example.org/moved"), notify=notes.append)
    assert res.failed == ["prEN 1"] and res.changed == []
    assert len(notes) == 1 and "host changed" in notes[0][1]


def test_notify_failure_is_reported_and_state_for_that_page_is_not_saved(curated_ok, tmp_path):
    state, hist = tmp_path / "state.json", tmp_path / "hist.csv"
    run(curated_ok, state, hist, date(2026, 10, 1),
        get=lambda url, timeout: Resp(PAGE), notify=lambda i: None)
    old = json.loads(state.read_text(encoding="utf-8"))["prEN 1"]

    def boom(item):
        raise RuntimeError("gh failed")

    res = run(curated_ok, state, hist, date(2026, 10, 8),
              get=lambda url, timeout: Resp(PAGE.replace("40.20", "50.20")), notify=boom)
    assert res.changed == ["prEN 1"] and "prEN 1" in res.failed
    assert json.loads(state.read_text(encoding="utf-8"))["prEN 1"] == old


APEX_ERROR = ("<html><body><h1>Sorry, this page isn't available</h1><p>Session state protection violation: "
              "This may be caused by manual alteration of a URL containing a checksum.</p></body></html>")


def test_run_marks_a_page_that_does_not_name_the_work_item_as_failed(curated_ok, tmp_path):
    notes = []
    res = run(curated_ok, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, 1),
              get=lambda url, timeout: Resp(APEX_ERROR), notify=notes.append)
    assert res.failed == ["prEN 1"] and res.changed == []
    state = tmp_path / "s.json"
    assert not state.exists() or "prEN 1" not in json.loads(state.read_text(encoding="utf-8"))
    assert len(notes) == 1 and "does not name" in notes[0][1]


def test_run_accepts_the_page_once_the_draft_is_published(curated_ok, tmp_path):
    published = PAGE.replace("prEN 1", "EN 1:2027")
    res = run(curated_ok, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, 1),
              get=lambda url, timeout: Resp(published), notify=lambda i: None)
    assert res.failed == []


def test_notify_failure_is_printed_to_stderr(curated_ok, tmp_path, capsys):
    def boom(item):
        raise RuntimeError("gh failed: missing label")

    run(curated_ok, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, 1),
        get=lambda url, timeout: Resp(APEX_ERROR), notify=boom)
    assert "gh failed: missing label" in capsys.readouterr().err


def test_a_reference_written_with_another_hyphen_still_names_the_work_item():
    for sign in ("\u2010", "\u2011", "\u2013", "\u2212"):  # hyphen, no-break hyphen, en dash, minus
        assert names_work_item(f"<p>prEN 18229{sign}1 Logging</p>", "prEN 18229-1"), ascii(sign)
        assert not names_work_item(f"<p>prEN 18229{sign}10 Logging</p>", "prEN 18229-1"), ascii(sign)


def test_a_dash_that_joins_the_reference_to_a_word_is_not_part_of_it():
    page = "<p>Logging\u2013prEN 18229-1\u2013Artificial Intelligence</p>"
    assert names_work_item(page, "prEN 18229-1")
    assert references_on_page(page) == ["prEN 18229-1"]
    assert not names_work_item(page, "prEN 18229")  # a digit after the hyphen is another part


def test_names_work_item_needs_the_whole_reference():
    assert not names_work_item("<p>prEN 18229-10 Robustness</p>", "prEN 18229-1")
    assert not names_work_item("<p>Seen 1 time</p>", "prEN 1")
    assert names_work_item("<p>prEN 18229-1 Logging</p>", "prEN 18229-1")
    assert names_work_item("<p>EN 18229-1:2027 Logging</p>", "prEN 18229-1")
    assert names_work_item("<p>EN 18286:2026</p>", "EN 18286:2026")


def test_references_on_page_lists_each_reference_once_as_written():
    page = ("<title>CEN</title><script>var x = 'EN 99';</script><p>prEN&nbsp;18229-1 Title Part 1</p>"
            "<p>Supersedes EN ISO/IEC 22989:2023, see prEN 18229-1 and FprEN 18228</p>")
    assert references_on_page(page) == ["prEN 18229-1", "EN ISO/IEC 22989:2023", "FprEN 18228"]
    assert references_on_page(APEX_ERROR) == []
    assert references_on_page("<p>Seen 1 time, OPEN 24 hours</p>") == []


def test_a_page_that_names_another_reference_is_reported_with_the_reference_found(curated_ok, tmp_path):
    notes = []
    renumbered = PAGE.replace("prEN 1", "prEN 7-2")
    res = run(curated_ok, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, 1),
              get=lambda url, timeout: Resp(renumbered), notify=notes.append)
    assert res.failed == ["prEN 1"] and res.changed == []
    state = tmp_path / "s.json"
    assert not state.exists() or "prEN 1" not in json.loads(state.read_text(encoding="utf-8"))
    title, body = notes[0]
    assert len(notes) == 1 and "failed" in title.lower()
    assert "- `prEN 1`: the page names prEN 7-2" in body
    assert "name another reference" in body and "`wi_ref`" in body
    assert "could not be fetched" not in body


def test_an_unreachable_page_is_not_reported_as_naming_another_reference(curated_ok, tmp_path):
    notes = []
    run(curated_ok, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, 1),
        get=lambda url, timeout: Resp("gone", 404), notify=notes.append)
    body = notes[0][1]
    assert "could not be fetched" in body and "HTTP 404" in body and "Check the URLs" in body
    assert "another reference" not in body


def test_an_error_page_served_with_200_is_reported_with_the_unreachable_pages(curated_ok, tmp_path):
    notes = []
    run(curated_ok, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, 1),
        get=lambda url, timeout: Resp(APEX_ERROR), notify=notes.append)
    body = notes[0][1]
    assert "could not be fetched" in body and "does not name prEN 1 or any other reference" in body
    assert "name another reference" not in body


def test_one_issue_keeps_the_two_kinds_of_failure_apart(curated_copy, tmp_path):
    p = curated_copy / "standards.csv"
    p.write_text(p.read_text(encoding="utf-8")
                 + "prEN 2,Other,D01,20,2026-01-01,,false,,https://standards.cencenelec.eu/x/2,2026-10-01,\n",
                 encoding="utf-8")
    notes = []

    def get(url, timeout):
        return Resp("gone", 404) if url.endswith("/2") else Resp(PAGE.replace("prEN 1", "prEN 7-2"))

    res = run(curated_copy, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, 1),
              get=get, notify=notes.append)
    assert res.failed == ["prEN 1", "prEN 2"]
    title, body = notes[0]
    assert len(notes) == 1 and "2 page(s) failed" in title
    fetched, renamed = body.split("name another reference")[0], body.split("name another reference")[1]
    assert "`prEN 2`: HTTP 404" in fetched and "`prEN 1`" not in fetched
    assert "`prEN 1`: the page names prEN 7-2" in renamed and "`prEN 2`" not in renamed


# --- the JTC 21 work programme: stage date and forecasted voting date are only there ---

PROGRAMME_URL = "https://standards.cencenelec.eu/ords/f?p=205:22:::::FSP_ORG_ID,FSP_LANG_ID:1,25&cs=1FFF"
PROGRAMME_PAGE = (Path(__file__).parent / "fixtures" / "work_programme.html").read_text(encoding="utf-8")
HEADER = ("wi_ref,title,deliverable_id,stage_code,stage_date,target_pub_date,ojeu_cited,ojeu_date,source_url,"
          "retrieved_at,link_basis,note\n")
WI_URL = "https://standards.cencenelec.eu/ords/f?p=205:110:::::FSP_PROJECT:{}&cs=1ABC"
ROW_1 = ("prEN 1,Risk management,D01,40,2026-03-01,2026-12-01,false,,"
         f"{WI_URL.format(101)},2026-10-01,sourced,\n")
VOTE_MOVED = PROGRAMME_PAGE.replace("<td >2026-12-01</td>", "<td >2027-02-15</td>")


def _with_programme(curated, tmp_path, rows=ROW_1, programme=PROGRAMME_PAGE, notify=None,
                    day=date(2026, 10, 1)):
    """Run the watch on work item pages that never change, with the given work programme page."""
    (curated / "standards.csv").write_text(HEADER + rows, encoding="utf-8")
    notes = []

    def get(url, timeout):
        if url == PROGRAMME_URL:
            return programme if isinstance(programme, Resp) else Resp(programme)
        wi = next(line.split(",")[0] for line in rows.splitlines() if url in line)
        return Resp(PAGE.replace("prEN 1", wi))

    res = run(curated, tmp_path / "s.json", tmp_path / "h.csv", day, get=get, notify=notify or notes.append,
              programme_url=PROGRAMME_URL)
    return res, notes


def _seen(tmp_path):
    return json.loads((tmp_path / "watch_programme.json").read_text(encoding="utf-8"))


def test_a_work_programme_row_that_matches_the_curated_table_opens_no_issue(curated_copy, tmp_path):
    res, notes = _with_programme(curated_copy, tmp_path)
    assert (res.programme_changed, res.failed, notes) == ([], [], [])
    assert _seen(tmp_path) == {"prEN 1": {
        "status": "Under Enquiry", "stage_code": "40", "stage_date": "2026-03-01",
        "voting_date": "2026-12-01", "checked_at": "2026-10-01"}}


def test_the_first_reading_is_compared_with_the_curated_table(curated_copy, tmp_path):
    stale = ROW_1.replace("2026-12-01", "2026-09-15")  # a forecast older than the work programme's
    res, notes = _with_programme(curated_copy, tmp_path, rows=stale)
    assert res.programme_changed == ["prEN 1"] and res.failed == []
    title, body = notes[0]
    assert len(notes) == 1
    assert title == "Check prEN 1: its row on the JTC 21 work programme changed (2026-10-01)"
    assert "differs from `data/curated/standards.csv`" in body
    assert "| Forecasted voting date | 2026-09-15 | 2026-12-01 | changed |" in body
    assert "| Current stage date | 2026-03-01 | 2026-03-01 |  |" in body and PROGRAMME_URL in body


def test_a_forecasted_voting_date_that_moves_opens_one_issue_and_only_once(curated_copy, tmp_path):
    _with_programme(curated_copy, tmp_path)
    res, notes = _with_programme(curated_copy, tmp_path, programme=VOTE_MOVED, day=date(2026, 10, 8))
    assert res.programme_changed == ["prEN 1"] and res.changed == [] and res.failed == []
    body = notes[0][1]
    assert len(notes) == 1 and "differs from what the watch read on 2026-10-01" in body
    assert "| Forecasted voting date | 2026-12-01 | 2027-02-15 | changed |" in body
    assert "`target_pub_date` 2026-12-01" in body
    assert _seen(tmp_path)["prEN 1"]["voting_date"] == "2027-02-15"
    again, notes = _with_programme(curated_copy, tmp_path, programme=VOTE_MOVED, day=date(2026, 10, 15))
    assert (again.programme_changed, notes) == ([], [])


def test_a_stage_that_moves_is_reported_with_status_and_date(curated_copy, tmp_path):
    _with_programme(curated_copy, tmp_path)
    moved = PROGRAMME_PAGE.replace("<td >Under Enquiry</td><td >2024-03-20</td><td >2026-03-01</td>",
                                   "<td >Under Approval</td><td >2024-03-20</td><td >2026-10-05</td>")
    res, notes = _with_programme(curated_copy, tmp_path, programme=moved, day=date(2026, 10, 8))
    body = notes[0][1]
    assert res.programme_changed == ["prEN 1"]
    assert "| Status | Under Enquiry (40) | Under Approval (50) | changed |" in body
    assert "| Current stage date | 2026-03-01 | 2026-10-05 | changed |" in body
    assert "| Forecasted voting date | 2026-12-01 | 2026-12-01 |  |" in body


def test_a_status_without_a_stage_code_is_reported_as_written(curated_copy, tmp_path):
    _with_programme(curated_copy, tmp_path)
    approved = PROGRAMME_PAGE.replace("<td >Under Enquiry</td>", "<td >Approved</td>")
    _, notes = _with_programme(curated_copy, tmp_path, programme=approved, day=date(2026, 10, 8))
    assert "| Status | Under Enquiry (40) | Approved (no stage code) | changed |" in notes[0][1]


def test_the_row_is_found_by_project_number_when_the_reference_was_renumbered(curated_copy, tmp_path):
    renumbered = PROGRAMME_PAGE.replace(">prEN 1</a>", ">prEN 7-2</a>")
    res, notes = _with_programme(curated_copy, tmp_path, programme=renumbered)
    assert (res.programme_changed, res.failed, notes) == ([], [], []) and "prEN 1" in _seen(tmp_path)


def test_the_row_is_found_by_reference_when_the_url_has_no_project_number(curated_copy, tmp_path):
    plain = ROW_1.replace(WI_URL.format(101), "https://standards.cencenelec.eu/x/1")
    res, notes = _with_programme(curated_copy, tmp_path, rows=plain)
    assert (res.failed, notes) == ([], []) and _seen(tmp_path)["prEN 1"]["stage_date"] == "2026-03-01"


def test_an_unreachable_work_programme_fails_the_run_and_the_pages_are_still_watched(curated_copy, tmp_path):
    res, notes = _with_programme(curated_copy, tmp_path, programme=Resp("gone", 503))
    assert res.failed == ["JTC 21 work programme"] and res.programme_changed == []
    title, body = notes[0]
    assert len(notes) == 1 and "1 page(s) failed" in title
    assert "could not be fetched" in body and "- `JTC 21 work programme`: HTTP 503" in body
    assert "prEN 1" in json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))


def test_an_error_page_in_place_of_the_work_programme_does_not_erase_what_was_read(curated_copy, tmp_path):
    _with_programme(curated_copy, tmp_path)
    before = _seen(tmp_path)
    res, notes = _with_programme(curated_copy, tmp_path, programme=APEX_ERROR, day=date(2026, 10, 8))
    assert res.failed == ["JTC 21 work programme"] and "work programme table not found" in notes[0][1]
    assert _seen(tmp_path) == before


def test_a_work_item_missing_from_the_work_programme_fails_unless_it_is_published(curated_copy, tmp_path):
    rows = (ROW_1
            + f"prEN 5,Gone,D01,20,2026-01-01,,false,,{WI_URL.format(555)},2026-10-01,sourced,\n"
            + f"EN 6:2026,Published,D01,60,2026-07-22,2026-07-22,true,2026-10-14,{WI_URL.format(666)},"
              "2026-10-01,sourced,\n")
    res, notes = _with_programme(curated_copy, tmp_path, rows=rows)
    assert res.failed == ["prEN 5"] and set(_seen(tmp_path)) == {"prEN 1"}
    body = notes[0][1]
    assert len(notes) == 1 and "not on the JTC 21 work programme:\n\n- `prEN 5`" in body
    assert "EN 6:2026" not in body and "could not be fetched" not in body


def test_a_change_whose_issue_could_not_be_opened_is_found_again_next_run(curated_copy, tmp_path, capsys):
    _with_programme(curated_copy, tmp_path)

    def boom(item):
        raise RuntimeError("gh failed")

    res, _ = _with_programme(curated_copy, tmp_path, programme=VOTE_MOVED, notify=boom, day=date(2026, 10, 8))
    assert res.programme_changed == [] and "prEN 1" in res.failed
    assert _seen(tmp_path)["prEN 1"]["voting_date"] == "2026-12-01" and "gh failed" in capsys.readouterr().err
    res, notes = _with_programme(curated_copy, tmp_path, programme=VOTE_MOVED, day=date(2026, 10, 15))
    assert res.programme_changed == ["prEN 1"] and len(notes) == 1


def test_without_a_work_programme_url_the_watch_reads_only_the_pages(curated_ok, tmp_path):
    urls = []

    def get(url, timeout):
        urls.append(url)
        return Resp(PAGE)

    run(curated_ok, tmp_path / "s.json", tmp_path / "h.csv", date(2026, 10, 1), get=get,
        notify=lambda i: None)
    assert urls == ["https://standards.cencenelec.eu/x/1"]
    assert not (tmp_path / "watch_programme.json").exists()
