from datetime import date

from aasm.curated import load_all
from aasm.report import quality_note


def test_quality_note_has_the_ess_sections_and_key_numbers(curated_ok):
    tables = load_all(curated_ok)
    coverage = [{"req_id": "R09", "status": "in_progress", "status_with_judged": "in_progress"},
                {"req_id": "R10", "status": "uncovered", "status_with_judged": "uncovered"}]
    lineage = {
        "retrieved_at": "2026-10-01T06:00:00Z",
        "rows": 120,
        "eurostat_updated": "2026-06-15T11:00:00+0200",
    }
    note = quality_note(tables, lineage, coverage, history=[], state={}, today=date(2026, 10, 1))
    for section in ("## Relevance", "## Accuracy", "## Timeliness", "## Coherence", "## Accessibility"):
        assert section in note
    assert "1 of 2 requirements" in note          # covered by at least one work item
    assert "Articles 8" in note
    assert "2026-10-01" in note                    # retrieved_at of standards
    assert "120 rows" in note


def test_quality_note_flags_stale_rows_and_missing_lineage(curated_ok):
    tables = load_all(curated_ok)
    note = quality_note(tables, None, [], history=[], state={}, today=date(2027, 2, 1))
    assert "older than 90 days: 1" in note
    assert "- Adoption data: not fetched." in note


def test_quality_note_says_when_the_coverage_was_not_derived_instead_of_counting_zero(curated_ok):
    note = quality_note(load_all(curated_ok), None, [], history=[], state={}, today=date(2026, 10, 1))
    assert "- Coverage not computed: run `aasm derive`, then `aasm report`." in note
    assert "0 of 2" not in note


def test_quality_note_counts_the_rows_with_a_public_source(curated_ok):
    tables = load_all(curated_ok)
    tables["deadlines"] = [dict(tables["deadlines"][0], source_url="")]
    note = quality_note(tables, None, [], history=[], state={}, today=date(2026, 10, 1))
    assert "- 6 of 7 curated rows have a public `source_url`;" in note  # the fixture has 7 rows


def test_quality_note_counts_one_in_the_singular(curated_ok):
    lineage = {"retrieved_at": "2026-10-01T06:00:00Z", "rows": 1, "eurostat_updated": "2026-06-15"}
    note = quality_note(load_all(curated_ok), lineage, [], history=[], state={}, today=date(2026, 10, 1))
    assert "2 deliverables of standardisation request M/593, 1 work item." in note
    assert "1 row retrieved" in note


def test_quality_note_lists_deliverables_without_work_items(curated_ok):
    tables = load_all(curated_ok)
    note = quality_note(tables, None, [], history=[], state={}, today=date(2026, 10, 1))
    assert "D09" in note


def test_pages_watched_counts_curated_work_items_not_state(curated_ok):
    tables = load_all(curated_ok)
    state = {"prEN 1": {}, "gone 9": {}, "gone 8": {}}
    note = quality_note(tables, None, [], history=[], state=state, today=date(2026, 10, 1))
    assert "Pages watched weekly: 1;" in note


def _with_links(tables, links):
    base = tables["standards"][0]
    tables["standards"] = [dict(base, wi_ref=f"prEN {i}", link_basis=basis, note=note)
                           for i, (basis, note) in enumerate(links, 1)]
    return tables


def test_quality_note_counts_judged_links_from_link_basis_not_from_the_wording_of_notes(curated_ok):
    links = [("judged", "Bias is part of data governance."), ("judged", "Same reading as above."),
             ("sourced", "No judgement here: the forecast date passed.")]
    tables = _with_links(load_all(curated_ok), links)
    note = quality_note(tables, None, [], history=[], state={}, today=date(2026, 10, 1))
    assert "link to a deliverable is a judgement: 2 of 3" in note
    assert "other caveats: 1" in note


def test_quality_note_separates_first_observations_from_stage_changes(curated_ok):
    history = [{"wi_ref": "prEN 1", "stage_code": "40", "observed_at": "2026-10-01"},
               {"wi_ref": "prEN 1", "stage_code": "50", "observed_at": "2026-10-08"},
               {"wi_ref": "prEN 2", "stage_code": "20", "observed_at": "2026-10-01"}]
    note = quality_note(load_all(curated_ok), None, [], history=history, state={}, today=date(2026, 10, 8))
    assert "stage changes observed: 1; first observations: 2" in note


def test_quality_note_counts_covered_requirements_on_public_sources_and_with_judged_links(curated_ok):
    coverage = [{"req_id": "R09", "status": "in_progress", "status_with_judged": "in_progress"},
                {"req_id": "R10", "status": "uncovered", "status_with_judged": "harmonised"}]
    note = quality_note(load_all(curated_ok), None, coverage, history=[], state={}, today=date(2026, 10, 1))
    assert ("1 of 2 requirements are covered by at least one work item linked by a public source "
            "at 2026-10-01; 2 of 2 counting the links that rest on this project's judgement.") in note
