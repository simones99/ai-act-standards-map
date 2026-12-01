"""The JTC 21 work programme: the one public page that shows the stage date and the forecasted voting date."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass

# CEN technical bodies (https://standards.cencenelec.eu/ords/f?p=CEN:6) -> CEN/CLC/JTC 21 -> Work programme.
# The checksum (cs=) belongs to this URL: if the site changes it, take the new link from there.
WORK_PROGRAMME_URL = ("https://standards.cencenelec.eu/ords/f?p=205:22:::::FSP_ORG_ID,FSP_LANG_ID:2916257,25"
                      "&cs=114251C6C0B684FBBC069923513BF6348")
# the work programme shows a status, not a stage code (docs/methodology.md, "Work items")
STATUS_CODES = {"Preliminary": "00", "Under Drafting": "20", "Under Enquiry": "40", "Under Approval": "50",
                "Published": "60"}
COLUMNS = {"status": "Status", "stage_date": "Current Stage", "voting_date": "Forecasted voting date"}

_ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
_CELL = re.compile(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", re.S | re.I)
_TAGS = re.compile(r"<[^>]+>")
_PROJECT = re.compile(r"FSP_PROJECT(?:,FSP_LANG_ID)?:(\d+)")
_WORK_ITEM = re.compile(r"\(WI=([^)]+)\)")
_LINK_TEXT = re.compile(r"<a\b[^>]*>(.*?)</a>", re.S | re.I)


@dataclass(frozen=True)
class Row:
    reference: str
    project: str | None
    work_item: str
    status: str
    stage_date: str
    voting_date: str


def _cell_text(cell: str) -> str:
    return " ".join(html.unescape(_TAGS.sub(" ", cell)).split())


def project_id(url: str) -> str | None:
    """The project number in a work item URL: it stays the same when CEN renumbers the reference."""
    m = _PROJECT.search(html.unescape(url))
    return m.group(1) if m else None


def parse_work_programme(page: str) -> list[Row]:
    """One row per work item. Columns are found by their header, so a column added or moved cannot shift a
    date into another field; a page without the three headers is not the work programme."""
    rows = [_CELL.findall(r) for r in _ROW.findall(page)]
    header = next((r for r in rows if "Project reference" in " ".join(map(_cell_text, r))), None)
    names = [_cell_text(c) for c in header] if header else []
    missing = [h for h in COLUMNS.values() if h not in names]
    if missing:
        raise ValueError(f"work programme table not found: no column {', '.join(missing)}")
    at = {field: names.index(h) for field, h in COLUMNS.items()}
    out = []
    for cells in rows:
        wi = _WORK_ITEM.search(cells[0]) if len(cells) == len(names) else None
        if not wi:
            continue
        link = _LINK_TEXT.search(cells[0])
        out.append(Row(reference=_cell_text(link.group(1)) if link else "", project=project_id(cells[0]),
                       work_item=wi.group(1), **{f: _cell_text(cells[i]) for f, i in at.items()}))
    if not out:
        raise ValueError("work programme table lists no work item")
    return out
