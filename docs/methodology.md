# Methodology

## Sources

| Source | Used for | How |
|---|---|---|
| Regulation (EU) 2024/1689, EUR-Lex, as amended by Regulation (EU) 2026/1744 (Digital Omnibus on AI) | Requirements of Articles 8–15, Annex III areas, application dates (Article 113) | Hand-curated; article and paragraph on every row |
| Commission Implementing Decision C(2025) 3871, standardisation request M/593 (Commission documents register) | The ten deliverables, their due date and the requirements they answer | Hand-curated. C(2025) 3871 repealed and replaced C(2023) 3215 with the same deliverables and a new due date (31 August 2025 instead of 30 April 2025) |
| CEN-CENELEC JTC 21 work programme and work item pages | Work items: reference, title, stage code, dates | Hand-curated from public pages; pages fingerprinted weekly |
| Official Journal of the EU, L series (Commission implementing decisions publishing references of harmonised standards under Article 40) | Harmonised standards cited under the AI Act | Hand-curated when a citation appears |
| Eurostat `isoc_eb_ain2` | Share of enterprises (10+ employees) using at least one AI technology, by NACE sector, country, year | API with lineage (URL, time, SHA-256, rows) |

## Stage codes

CEN-CENELEC harmonised stage codes: 00 preliminary, 10 proposal, 20 preparatory, 30 committee, 40 enquiry, 50 approval, 60 publication, 90 review, 95 withdrawal. Only the first two digits are kept.

## Coverage status

For each requirement `req_id` at a date `as_of`:

1. Take the deliverables whose `covers_req_ids` includes `req_id`.
2. Take the work items whose `deliverable_id` is one of those and whose `stage_date` is on or before `as_of`. A stage dated after `as_of` has not been reached and is ignored.
3. A status is `harmonised` if any work item has `ojeu_cited = true` with `ojeu_date` on or before `as_of`; else `published` if any has `stage_code` 60 or 90 (95, withdrawal, does not count); else `in_progress` if any work item exists; else `uncovered`.

Step 3 is applied twice, and `coverage_by_requirement.csv` has one column for each result:

- `status` is the status on public sources alone. It leaves out every work item linked by judgement: one whose deliverable is linked to the requirement with `link_basis = judged` in `request_deliverables.csv`, or whose own link to the deliverable has `link_basis = judged` in `standards.csv`.
- `status_with_judged` counts those work items too.

`n_judged` is the number of work items linked by judgement. The other counts (`n_work_items`, `n_at_enquiry_or_later`, `n_published`, `n_harmonised`) include them. The site shows `status` first and `status_with_judged` beside it; where the two differ it colours neither. Before version 0.1.2 the file had a single `status` column, which counted judged links: it is what `status_with_judged` holds now.

A requirement with no deliverable (Article 8, the umbrella clause) is `uncovered` with `n_deliverables = 0`, which the site shows as such.

Article 11 (technical documentation) has no deliverable of its own. Annex II of C(2025) 3871 asks CEN and Cenelec to cover it in other harmonised standards, particularly the one on the quality management system, so `request_deliverables.csv` maps Article 11 to D09. Deliverable D09 is written for Article 17, so this link is a judgement (`link_basis = judged`): on public sources alone Article 11 is `uncovered`, and only `status_with_judged` follows the quality management work items. When that column reads `harmonised`, it means that a standard this project links to Article 11 is cited in the Official Journal. The implementing decision that cites it does not list which requirements it covers, and the presumption of conformity applies only to the extent that the standard covers them (Article 40(1)); this project has no public source on how far it covers Article 11.

## Timeline

For each work item and each application date in `deadlines.csv`: `days_target_to_deadline = deadline_date - target_pub_date`; negative means the target publication falls after the deadline (`late_vs_deadline = true`). No target date, or a withdrawn work item (stage 95), gives `unknown`. A target date already past at `as_of` for a work item not yet published (stage below 60) gives `target_passed` with no day count: the work programme does not show whether a vote took place, so a forecast that has passed says nothing about lateness.

## Work items

`standards.csv` lists the JTC 21 work items whose public page names mandate M/613 (the CEN-CENELEC reference for C(2025) 3871) and says that an OJEU citation is expected under Regulation (EU) 2024/1689. Work items under the same mandate with no citation expected (supporting standards and technical reports) are left out. Where the link to a deliverable is a judgement, the row has `link_basis = judged` and says why in `note`; every other row has `link_basis = sourced`. `request_deliverables.csv` has the same column for the link between a deliverable and the requirements it covers.

The JTC 21 work programme shows a status, not a stage code. The status is recorded as: Preliminary 00, Under Drafting 20, Under Enquiry 40, Under Approval 50, Published 60. "Under Drafting" is the work programme's word; the stage list above calls code 20 "preparatory", which is the `stage_name` the derived tables show. `stage_date` is the date of the current stage on the work programme. `target_pub_date` is the forecasted voting date on the work programme (availability usually follows by a few weeks); for a published standard it is the date of availability (DAV).

Work item pages carry a checksum (`cs=`) in their URL. Without it the site answers 200 with an error page, so `watch-standards` treats a page that does not name its work item as failed.

If CEN changes the checksums, the old URLs show that error page and the weekly issue lists every work item as not readable. To get the new ones:

1. Open the [CEN technical bodies](https://standards.cencenelec.eu/ords/f?p=CEN:6), then CEN/CLC/JTC 21, then "Work programme". Each reference in the table links to the page of its work item. A published standard is no longer there: look for it under "Published Standards", beside "Work programme".
2. Copy the whole link, `cs=` included, into `source_url` in `data/curated/standards.csv`. The project number after `FSP_PROJECT` must stay the same: it says that the page is about the same work item.
3. If the link of the work programme has changed too, update `WORK_PROGRAMME_URL` in `src/aasm/programme.py`.
4. Run `aasm check` and `aasm watch-standards --no-issues`: no page must fail. This run opens no issue, but it records what it read, so a change printed on a `[notify]` line will not be reported again. Before committing `watch_state.json` and `watch_programme.json`, open the page of each such line and update `standards.csv` if the stage or the dates moved.

### Renumbering of November 2026

Between 2026-11-10 and 2026-11-16 CEN renumbered eight work items into one series, prEN 18229 "AI system requirements", Parts 1 to 8. The projects are the same: each keeps its Work Item Number and its page URL. Only the reference and the title changed.

| Until November 2026 | Since | Work Item Number | Subject |
|---|---|---|---|
| prEN 18284 | prEN 18229-1 | JT021037 | Quality and governance of data sets |
| prEN 18283 | prEN 18229-2 | JT021036 | Managing bias |
| prEN 18229-1 | prEN 18229-3 | JT021008 | Logging |
| prEN 18229-2 | prEN 18229-4 | JT021047 | Transparency |
| prEN 18229-3 | prEN 18229-5 | JT021056 | Human oversight |
| prEN 18229-4 | prEN 18229-6 | JT021058 | Accuracy |
| prEN 18229-5 | prEN 18229-7 | JT021059 | Robustness |
| prEN 18282 | prEN 18229-8 | JT021029 | Cybersecurity |

The references prEN 18229-1 to -5 now name other work items than before: a statement dated before the renumbering uses the old meaning. `standards.csv` carries the new reference. In `standards_history.csv` and `watch_state.json` the rows observed under an old reference were moved to the new one on 2026-12-01, so the history of a work item stays in one piece; this is the one time those files were edited by hand.

## Weekly watch

`watch-standards` fetches the public page behind each work item, strips scripts, styles and tags, normalises whitespace and hyphens (CEN swaps "–" and "-" in titles) and hashes the visible text. A different hash opens a GitHub issue; a person reads the page and updates `standards.csv`. The script never edits curated data. `standards_history.csv` records each stage change with the date it was observed. When pages fail, the one issue it opens keeps two cases apart. A page that could not be read (network error, HTTP error, another host, or an error page that names no reference) is listed with the reason: check its URL. A page that was read but names another reference is listed with the references found on it: the work item may have been renumbered, and `wi_ref` is what needs checking.

The page of a work item not yet published shows its status and no date: the date of the current stage and the forecasted voting date are only on the JTC 21 work programme. So `watch-standards` reads the work programme too, finds the row of each work item by the project number in its URL (which a renumbering does not change) and compares status, current stage date and forecasted voting date with what it read the week before, kept in `data/watch_programme.json`. The first time it reads a row it compares it with `standards.csv` instead. A difference opens one issue for that work item, with the values before and now; the next run compares with the new values, so a change is reported once. A work item at stage 60 or later is not expected on the work programme. One that is not published and is not there, or a work programme that cannot be read, makes the run fail and is listed in the failure issue. The URL of the work programme is in `src/aasm/programme.py`, with the path to find it again if its checksum changes.

## Adoption data

`fetch-eurostat` refuses a response with no data for one of the countries or sectors listed in `src/aasm/eurostat.py`, and leaves the last good `adoption.csv` in place. When Eurostat cannot be reached or its response is refused, the weekly run goes on with the last good file and the `eurostat-status` job fails, so the failure is visible. 
With `--from-file` nothing is downloaded: `lineage.json` has `source_file`, its `url` is null and `retrieved_at` is when the file was read. The file is taken as it is, with the countries and sectors it has: the check for missing ones does not apply. Without `--out` the result replaces the tables in `data/fetched/`, so give another folder for a file that covers only a part.

## Limits

- Stage dates are the dates shown on public pages, which may lag the committee's decisions.
- The link between a work item and a deliverable is sometimes a judgement; such rows have `link_basis = judged` and a `note`. A `note` on its own is a caveat, not a judgement.
- Application dates are those in force: Regulation (EU) 2024/1689 as amended by Regulation (EU) 2026/1744, which moved the Annex III date from 2 August 2026 to 2 December 2027 and the Annex I date from 2 August 2027 to 2 August 2028. Superseded dates stay in `note`. Proposals to amend them are recorded in `note` until adopted.
