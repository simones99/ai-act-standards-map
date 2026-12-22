import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_states_the_perimeter_and_the_two_rules():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in ("Articles 8–15", "Annex III", "describes, it does not interpret", "public sources",
                   "aasm check", "CC BY 4.0", "MIT"):
        assert needle in text, needle


def test_methodology_defines_the_four_statuses():
    text = (ROOT / "docs" / "methodology.md").read_text(encoding="utf-8")
    for s in ("uncovered", "in_progress", "published", "harmonised", "stage_date", "as_of"):
        assert s in text, s


def test_citation_file_is_valid_enough():
    text = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    assert "cff-version" in text and "title" in text and "version: 0.1.2" in text


def test_results_are_dated():
    text = (ROOT / "docs" / "results.md").read_text(encoding="utf-8")
    assert re.search(r"As of \d{4}-\d{2}-\d{2}", text)


def test_methodology_points_to_the_l_series_for_citations():
    text = (ROOT / "docs" / "methodology.md").read_text(encoding="utf-8")
    assert "L series" in text and "C series" not in text


def test_no_document_claims_a_uni_catalogue_source():
    for path in ("README.md", "docs/methodology.md", "site/templates/index.html.j2"):
        assert "UNI" not in (ROOT / path).read_text(encoding="utf-8").replace("UNIQUE", ""), path


def test_readme_and_methodology_state_the_two_statuses_and_the_columns_that_hold_them():
    for path in ("README.md", "docs/methodology.md"):
        text = (ROOT / path).read_text(encoding="utf-8")
        for needle in ("`status`", "`status_with_judged`", "public sources alone"):
            assert needle in text, (path, needle)
    assert "`n_judged`" in (ROOT / "docs" / "methodology.md").read_text(encoding="utf-8")


def test_the_old_references_that_name_another_work_item_are_the_five_of_the_renumbering_table():
    methodology = (ROOT / "docs" / "methodology.md").read_text(encoding="utf-8")
    table = re.findall(r"^\| (prEN \S+) \| (prEN \S+) \| JT\d+ \|", methodology, re.M)
    reused = {old for old, _ in table} & {new for _, new in table}
    assert reused == {f"prEN 18229-{n}" for n in (1, 2, 3, 4, 5)}
    assert "The references prEN 18229-1 to -5 now name other work items than before" in methodology
    intro = (ROOT / "docs" / "results.md").read_text(encoding="utf-8").split("\n## ")[0]
    assert "five of the old numbers, prEN 18229-1 to -5, now belong to other work items" in intro


def test_a_passed_forecast_is_never_said_to_be_without_a_vote():
    # the work programme shows a forecast and a status, not whether a vote took place
    texts = {name: (ROOT / name).read_text(encoding="utf-8")
             for name in ("docs/methodology.md", "data/curated/standards.csv")}
    texts["latest results"] = next(iter(_results_sections().values()))
    for name, text in texts.items():
        assert "does not show whether a vote took place" in text, name
        assert "passed without a vote" not in text and "went by without a vote" not in text, name


def _results_sections():
    text = (ROOT / "docs" / "results.md").read_text(encoding="utf-8")
    return {part.split("\n", 1)[0].strip(): part for part in text.split("\n## As of ")[1:]}


def test_latest_results_come_first():
    dates = list(_results_sections())
    assert len(dates) > 1 and dates == sorted(dates, reverse=True)


def test_results_of_2026_12_22_have_both_work_items_of_article_10_at_enquiry_or_later():
    section = _results_sections()["2026-12-22"]
    assert "| 10 | Data and data governance | 1 | 2 | 2 | 0 | 0 | in_progress | in_progress |" in section
    assert "prEN 18229-1 (data sets) has been under approval since 2026-12-21" in section
    assert "prEN 18229-2 (bias), linked by judgement, has been under enquiry since 2026-10-01" in section


def test_results_of_2026_12_22_count_the_work_items_by_stage_and_by_forecast():
    section = _results_sections()["2026-12-22"]
    assert ("Of the 11 work items, 1 is published (EN 18286:2026, the only one cited in the Official Journal)"
            ", 5 are under approval, 2 under enquiry and 3 under drafting.") in section
    assert "4 of the 10 work items not yet published have a forecasted voting date that has passed" in section
    assert "The other 6 have a forecasted voting date before the Annex III application date" in section
    assert "The shortest gap is 134 days" in section and "for prEN 18229-1 it is 259 days" in section


def test_results_of_2026_12_22_say_the_limits_of_what_they_state():
    section = _results_sections()["2026-12-22"]
    for limit in ("Article 8 reads `uncovered` by construction: no deliverable in C(2025) 3871 names it.",
                  "The watch has no reading between those two dates",
                  "2 December 2027 (Article 113, third paragraph, point (c)(i), of Regulation (EU)"):
        assert limit in section, limit


def test_results_of_2026_12_22_list_the_four_forecasts_that_have_passed():
    section = _results_sections()["2026-12-22"]
    for row in ("| prEN 18229-8, Cybersecurity | D08 | Under Approval | 2026-07-30 | 2026-07-15 |",
                "| prEN 18285, Conformity assessment | D10 | Under Drafting | 2024-10-16 | 2026-07-29 |",
                "| prEN 18228, Risk management | D01 | Under Approval | 2026-07-30 | 2026-09-30 |",
                "| prEN 18229-3, Logging | D03 | Under Approval | 2026-08-20 | 2026-11-30 |"):
        assert row in section, row


def test_results_of_2026_11_10_give_article_11_its_two_statuses_side_by_side():
    section = _results_sections()["2026-11-10"]
    assert "| On public sources alone | Counting judged links |" in section
    assert "| 11 | Technical documentation | 1 | 1 | 1 | 1 | 1 | uncovered | harmonised |" in section
    assert "0 read `harmonised`, 6 read `in_progress` and 2 read `uncovered`" in section


def test_results_of_2026_11_06_say_they_follow_the_earlier_single_status():
    section = _results_sections()["2026-11-06"]
    assert "status_with_judged" in section and "before version 0.1.2" in section
