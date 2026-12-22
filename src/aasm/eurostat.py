"""Eurostat isoc_eb_ain2: share of enterprises (10+ employees) using AI, by NACE sector, country and year."""
from __future__ import annotations

import csv
import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

import requests

TABLE = "isoc_eb_ain2"
API = f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{TABLE}"
INDICATOR = "E_AI_TANY"   # enterprises using at least one AI technology
UNIT = "PC_ENT"           # % of enterprises
SIZE = "GE10"             # 10 employees or more
GEOS = ["EU27_2020", "AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "ES", "FI", "FR", "HR", "HU",
        "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"]
# every sector and aggregate the table has; if Eurostat drops or renames one, change it here
NACE = ["C", "C-E", "C-F", "C10-C12", "C10-C18", "C10-S951_X_K", "C13-C15", "C16-C18", "C19", "C19-C23",
        "C20", "C21", "C22_C23", "C24_C25", "C26", "C26-C33", "C27", "C27_C28", "C28", "C29_C30", "C31-C33",
        "D", "D35", "D_E", "E", "F", "G", "G45", "G45-S951_X_K", "G46", "G47", "H", "I", "I55", "ICT", "J",
        "J58-J60", "J61", "J62_J63", "L", "L68", "L_M", "M", "M69-M71", "M72", "M73-M75", "N",
        "N77-N82_X_N79", "N79", "S951"]
ADOPTION_COLUMNS = ("nace_r2", "geo", "year", "value", "flag")


def build_url(geos: list[str]) -> str:
    params = [("format", "JSON"), ("lang", "EN"), ("size_emp", SIZE), ("indic_is", INDICATOR), ("unit", UNIT)]
    params += [("geo", g) for g in geos]
    return f"{API}?{urlencode(params)}"


def _at(seq, flat: int):
    """A value or status cell: JSON-stat writes them as a sparse dict or as a list."""
    if isinstance(seq, dict):
        return seq.get(str(flat))
    return seq[flat] if flat < len(seq) else None


def decode_jsonstat(js: dict) -> list[dict]:
    """JSON-stat 2.0 dataset -> rows {dimension: code, ..., value, flag}; keeps flagged empty cells."""
    ids, sizes = js["id"], js["size"]
    cats = []
    for dim in ids:
        index = js["dimension"][dim]["category"]["index"]
        if isinstance(index, list):
            ordered = index
        else:
            ordered = [c for c, _ in sorted(index.items(), key=lambda kv: kv[1])]
        cats.append(ordered)
    if [len(c) for c in cats] != sizes:
        raise ValueError("JSON-stat: inconsistent dimensions")
    values, status = js.get("value", {}), js.get("status", {})
    rows = []
    for flat, combo in enumerate(product(*cats)):
        v = _at(values, flat)
        f = (_at(status, flat) or "").replace("|", "").strip().lower()
        if v is not None or f:
            rows.append({**dict(zip(ids, combo, strict=True)), "value": v, "flag": f})
    return rows


def _codes(js, dim: str) -> list[str]:
    """The codes of a dimension. Eurostat can answer 200 with an error in place of the dataset."""
    try:
        return list(js["dimension"][dim]["category"]["index"])
    except (KeyError, TypeError) as exc:
        raise ValueError(f"{TABLE}: not the expected dataset, no dimension {dim}: {str(js)[:300]}") from exc


def to_adoption_rows(js: dict, geos: list[str], nace: Sequence[str] = ()) -> list[dict]:
    """The adoption indicator in percent for `geos`. A geo, or a sector of `nace`, that the response does
    not have raises ValueError: a shorter table must not pass for a new one."""
    for dim, wanted in (("indic_is", [INDICATOR]), ("unit", [UNIT])):
        missing = sorted(set(wanted) - set(_codes(js, dim)))
        if missing:
            raise ValueError(f"{TABLE}: requested {dim} not in response: {', '.join(missing)}")
    out = []
    for r in decode_jsonstat(js):
        if r["indic_is"] != INDICATOR or r["unit"] != UNIT or r["geo"] not in geos:
            continue
        out.append({"nace_r2": r["nace_r2"], "geo": r["geo"], "year": r["time"],
                    "value": None if r["value"] is None else round(float(r["value"]), 1), "flag": r["flag"]})
    # on the rows, not on the index: a country or a sector can be listed and have no cell
    for dim, wanted in (("geo", geos), ("nace_r2", nace)):
        missing = sorted(set(wanted) - {r[dim] for r in out})
        if missing:
            raise ValueError(f"{TABLE}: requested {dim} not in response: {', '.join(missing)}")
    out.sort(key=lambda r: (r["nace_r2"], r["geo"], r["year"]))
    return out


def fetch(out_dir: Path, geos: list[str] = GEOS, get=requests.get, nace: Sequence[str] = NACE,
          source_file: str | None = None) -> dict:
    """Write adoption.csv and lineage.json. With `source_file` the bytes come from a saved response: the
    lineage names the file instead of a URL, and `retrieved_at` is when the file was read."""
    url = build_url(geos)
    resp = get(url, timeout=60)
    resp.raise_for_status()
    raw: bytes = resp.content
    rows = to_adoption_rows(json.loads(raw), geos, nace)
    out_dir.mkdir(parents=True, exist_ok=True)
    lineage = {
        "table": TABLE,
        "url": None if source_file else url,
        **({"source_file": source_file} if source_file else {}),
        "retrieved_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "rows": len(rows),
        "eurostat_updated": json.loads(raw).get("updated"),
        "licence": "Source: Eurostat",
    }
    # both files are complete before either takes the place of the last good one
    with TemporaryDirectory(dir=out_dir, prefix=".fetch-") as tmp:
        with (Path(tmp) / "adoption.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=ADOPTION_COLUMNS, lineterminator="\n")
            w.writeheader()
            for r in rows:
                w.writerow({**r, "value": "" if r["value"] is None else r["value"]})
        (Path(tmp) / "lineage.json").write_text(json.dumps(lineage, indent=2) + "\n", encoding="utf-8")
        for name in ("adoption.csv", "lineage.json"):
            (Path(tmp) / name).replace(out_dir / name)
    return lineage


def fetch_from_file(out_dir: Path, path: Path, geos: list[str] | None = None) -> dict:
    """Offline mode for tests and CI: read a saved JSON-stat response instead of calling the API.

    Without `geos`, every geo in the saved file is kept (it may cover fewer countries than GEOS), and so is
    every sector (it may have fewer than NACE).
    """
    raw = path.read_bytes()
    if geos is None:
        geos = _codes(json.loads(raw), "geo")

    class _Resp:
        status_code = 200
        content = raw

        def raise_for_status(self):
            pass

    return fetch(out_dir, geos, get=lambda url, timeout: _Resp(), nace=(), source_file=path.name)
