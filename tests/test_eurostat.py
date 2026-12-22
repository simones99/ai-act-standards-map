import csv
import json
from pathlib import Path

import pytest

from aasm.eurostat import GEOS, build_url, decode_jsonstat, fetch, fetch_from_file, to_adoption_rows

FIX = Path(__file__).parent / "fixtures" / "isoc_eb_ain2.json"


def test_decode_returns_one_row_per_cell_with_value_or_flag():
    js = json.loads(FIX.read_text(encoding="utf-8"))
    rows = decode_jsonstat(js)
    assert rows, "no rows decoded"
    assert set(rows[0]) == {"freq", "size_emp", "nace_r2", "indic_is", "unit", "geo", "time", "value", "flag"}


def test_adoption_rows_keep_only_the_adoption_indicator_in_percent():
    js = json.loads(FIX.read_text(encoding="utf-8"))
    rows = to_adoption_rows(js, geos=["IT", "EU27_2020"])
    assert rows
    assert {r["geo"] for r in rows} <= {"IT", "EU27_2020"}
    assert all(set(r) == {"nace_r2", "geo", "year", "value", "flag"} for r in rows)
    assert all(r["value"] is None or 0 <= float(r["value"]) <= 100 for r in rows)


def test_missing_requested_geo_raises():
    js = json.loads(FIX.read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="geo"):
        to_adoption_rows(js, geos=["IT", "XX"])


def test_build_url_lists_every_geo_and_pins_the_indicator():
    url = build_url(["IT", "DE"])
    assert url.startswith("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/isoc_eb_ain2?")
    assert "geo=IT" in url and "geo=DE" in url
    assert "indic_is=E_AI_TANY" in url and "unit=PC_ENT" in url and "size_emp=GE10" in url


def test_fetch_writes_csv_and_lineage(tmp_path):
    raw = FIX.read_bytes()

    class Resp:
        status_code = 200
        content = raw

        def raise_for_status(self):
            pass

        def json(self):
            return json.loads(raw)

    lineage = fetch(tmp_path, geos=["IT", "EU27_2020"], nace=["C", "N"], get=lambda url, timeout: Resp())
    rows = list(csv.DictReader((tmp_path / "adoption.csv").open(encoding="utf-8")))
    assert rows and rows[0].keys() == {"nace_r2", "geo", "year", "value", "flag"}
    saved = json.loads((tmp_path / "lineage.json").read_text(encoding="utf-8"))
    assert saved == lineage
    assert saved["table"] == "isoc_eb_ain2"
    assert saved["rows"] == len(rows)
    assert len(saved["sha256"]) == 64
    assert saved["retrieved_at"].endswith("Z")
    assert saved["url"] == build_url(["IT", "EU27_2020"])


def _live(raw):
    """A stand-in for the Eurostat API: every request gets this body."""
    class Resp:
        content = raw

        def raise_for_status(self):
            pass

    return lambda url, timeout: Resp()


def test_lineage_of_a_saved_file_names_the_file_and_not_the_live_url(tmp_path):
    lineage = fetch_from_file(tmp_path, FIX)
    assert lineage["source_file"] == "isoc_eb_ain2.json"
    assert lineage["url"] is None  # nothing was downloaded
    assert json.loads((tmp_path / "lineage.json").read_text(encoding="utf-8")) == lineage


def test_a_response_without_a_sector_is_refused_and_the_last_good_file_stays(tmp_path):
    (tmp_path / "adoption.csv").write_text("last good file", encoding="utf-8")
    with pytest.raises(ValueError, match="nace_r2.*C19"):  # the fixture has sector C, not C19
        fetch(tmp_path, geos=["IT", "EU27_2020"], nace=["C", "C19"], get=_live(FIX.read_bytes()))
    assert (tmp_path / "adoption.csv").read_text(encoding="utf-8") == "last good file"
    assert not (tmp_path / "lineage.json").exists()


def test_a_write_that_fails_halfway_leaves_the_last_good_files(tmp_path):
    resource = pytest.importorskip("resource")  # not on Windows
    good = {"adoption.csv": "last good file", "lineage.json": "its lineage"}
    for name, text in good.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (500, limits[1]))  # like a full disk: no file over 500 bytes
    try:
        with pytest.raises(OSError):
            fetch_from_file(tmp_path, FIX)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limits)
    assert {p.name: p.read_text(encoding="utf-8") for p in tmp_path.iterdir()} == good


def test_a_country_that_is_listed_but_has_no_cell_is_refused():
    js = json.loads(FIX.read_text(encoding="utf-8"))
    n_geo, n_time = js["size"][-2:]
    italy = js["dimension"]["geo"]["category"]["index"]["IT"]
    for cells in ("value", "status"):
        js[cells] = {i: v for i, v in js[cells].items() if int(i) // n_time % n_geo != italy}
    with pytest.raises(ValueError, match="geo.*IT"):
        to_adoption_rows(js, geos=["IT", "EU27_2020"])


def test_every_published_sector_is_required_by_default(tmp_path):
    # the fixture has 11 of the 50 sectors: the plain call must refuse it, naming one that is not there
    with pytest.raises(ValueError, match="nace_r2.*C19.*S951"):
        fetch(tmp_path, geos=["IT", "EU27_2020"], get=_live(FIX.read_bytes()))


def test_default_geos_include_italy_and_eu():
    assert "IT" in GEOS and "EU27_2020" in GEOS
