from pathlib import Path

import pytest

from aasm.programme import parse_work_programme, project_id

PROGRAMME = (Path(__file__).parent / "fixtures" / "work_programme.html").read_text(encoding="utf-8")


def test_parse_reads_one_row_per_work_item_with_status_and_dates():
    rows = parse_work_programme(PROGRAMME)
    assert [r.reference for r in rows] == ["prCEN/TS", "prEN 1", "prEN 2"]
    one = rows[1]
    assert (one.project, one.work_item, one.status) == ("101", "JT000001", "Under Enquiry")
    assert (one.stage_date, one.voting_date) == ("2026-03-01", "2026-12-01")


def test_parse_reads_an_empty_cell_as_no_date():
    first, _, last = parse_work_programme(PROGRAMME)
    assert (first.stage_date, first.voting_date) == ("2024-06-10", "")
    assert (last.stage_date, last.voting_date) == ("2026-01-01", "2027-05-05")


def test_parse_finds_the_columns_by_their_headers_not_by_their_position():
    moved = PROGRAMME.replace('<th><div class="title">Initial Date</div></th>', "").replace(
        "<td >2024-03-20</td>", "")
    one = next(r for r in parse_work_programme(moved) if r.reference == "prEN 1")
    assert (one.status, one.stage_date, one.voting_date) == ("Under Enquiry", "2026-03-01", "2026-12-01")


def test_parse_refuses_a_page_without_the_expected_columns():
    with pytest.raises(ValueError, match="Forecasted voting date"):
        parse_work_programme(PROGRAMME.replace("Forecasted voting date", "Vote"))
    with pytest.raises(ValueError):
        parse_work_programme("<html><body><h1>Sorry, this page isn't available</h1></body></html>")


def test_project_id_is_read_from_both_shapes_of_work_item_url():
    base = "https://standards.cencenelec.eu/ords/f?p=205:110:::::"
    assert project_id(base + "FSP_PROJECT,FSP_LANG_ID:80364,25&cs=16B9") == "80364"
    assert project_id(base + "FSP_PROJECT:80556&cs=14AE") == "80556"
    assert project_id("https://standards.cencenelec.eu/x/1") is None
