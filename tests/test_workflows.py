import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _job(workflow: str, name: str) -> str:
    """Text of one job: from its `  name:` line to the next job or the end of the file."""
    lines = (ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8").splitlines()
    start = lines.index(f"  {name}:")
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"  \S", lines[i])), len(lines))
    return "\n".join(lines[start:end])


def test_publish_runs_only_when_switched_on():
    # a gate on github.event.repository.private is open when the event payload has no repository object
    assert "if: ${{ vars.PUBLISH_PAGES == 'true' }}" in _job("weekly.yml", "publish")


def test_a_eurostat_failure_does_not_stop_the_watch_and_still_shows_as_a_failed_run():
    update = _job("weekly.yml", "update")
    fetch = update[update.index("- name: Fetch Eurostat"):update.index("- name: Watch the public pages")]
    assert "id: eurostat" in fetch and "continue-on-error: true" in fetch
    assert "eurostat: ${{ steps.eurostat.outcome }}" in update  # outcome: the result before continue-on-error
    status = _job("weekly.yml", "eurostat-status")
    assert "if: ${{ needs.update.outputs.eurostat == 'failure' }}" in status and "exit 1" in status
