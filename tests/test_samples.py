"""Every samples.json fits its own manifest as the api node loads it (decentai docs/6-api/13-agents.md#samples): its
files exist and are small, its records are of a kind of data the manifest declares, each thing kept where its field
says and typed right, the required ones given, and each "@ref" names a row before it; and the dates the example
prompts name are the dates the samples hold."""

import json
import re
from datetime import date
from decimal import Decimal

import pytest

from tests.harness import Agents, Records, Refusal, file_type

AGENTS = Agents().folders
WITH_SAMPLES = sorted(agent_id for agent_id, folder in AGENTS.items() if (folder / "samples.json").is_file())
POINTER = re.compile(r"@([a-z][a-z0-9_]{0,39})")


def samples(agent_id: str) -> dict:
    return json.loads((AGENTS[agent_id] / "samples.json").read_text(encoding="utf-8"))


def fields(row: dict) -> dict:
    return {**row.get("keys", {}), **row.get("values", {})}


def problems(agent_id: str) -> list[str]:
    folder = AGENTS[agent_id]
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    kinds = {kind["id"]: kind for kind in (manifest.get("records") or {}).get("data") or []}
    found, made = samples(agent_id), set()
    wrong = [] if str(found.get("story") or "").strip() else ["story: words for the member"]
    if len(found.get("records") or []) + len(found.get("files") or []) > 200:
        wrong.append("more than 200 rows")
    for row in found.get("files") or []:
        path = folder / str(row.get("path"))
        if not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
            wrong.append(f"{row}: a file, at most 2 MiB")
        wrong += [f"{row['ref']}: two rows have it"] if row.get("ref") in made else []
        made.add(row.get("ref"))
    for row in found.get("records") or []:
        kind = kinds.get(row.get("kind"))
        if kind is None:
            wrong.append(f"{row.get('kind')}: no kind of data of the manifest")
            continue
        pointed = [value[1:] for value in fields(row).values() if isinstance(value, str) and POINTER.fullmatch(value)]
        wrong += [f"{row['kind']}: @{name} names no row before it" for name in pointed if name not in made]
        given = {where: {name: value for name, value in row.get(where, {}).items()
                         if not (isinstance(value, str) and POINTER.fullmatch(value))} for where in ("keys", "values")}
        try:
            Records.written(kind, given["keys"], given["values"])
        except Refusal as refused:
            if not (pointed and "must have" in str(refused)):
                wrong.append(f"{row['kind']}: {refused}")
        wrong += [f"{row['ref']}: two rows have it"] if row.get("ref") in made else []
        made.add(row.get("ref"))
    return wrong


def test_the_agents_that_keep_records_ship_samples():
    assert WITH_SAMPLES == ["documents", "expenses", "note", "sheets", "tasks", "timesheets"]


@pytest.mark.parametrize("agent_id", WITH_SAMPLES)
def test_each_one_fits_its_manifest(agent_id):
    assert problems(agent_id) == []


def test_the_renewals_keep_their_notice_deadlines():
    """The lease the example prompt names: renews 1 March 2027 with 90 days' notice, so the day to act is 1 December
    2026."""
    leases = [fields(row) for row in samples("tasks")["records"]
              if row["kind"] == "agreement" and fields(row)["kind"] == "lease"]
    assert leases and leases[0]["notice_deadline"] == "2026-12-01"
    assert leases[0]["renewal_date"] == "2027-03-01"


def test_the_timesheet_week_has_one_short_day():
    """The week the example prompt names: 7 September 2026, every entry in its own ISO week, and by Thursday the 10th
    only Wednesday short."""
    by_day = {}
    for row in samples("timesheets")["records"]:
        if row["kind"] != "entry":
            continue
        found = fields(row)
        year, week, _ = date.fromisoformat(found["date"]).isocalendar()
        assert found["week"] == f"{year}-W{week:02d}", found
        by_day[found["date"]] = by_day.get(found["date"], Decimal(0)) + Decimal(found["hours"])
    assert sorted(day for day, hours in by_day.items() if hours < 8) == ["2026-09-09"]


def test_every_sample_file_is_small_and_plain():
    for agent_id in WITH_SAMPLES:
        for item in samples(agent_id).get("files") or []:
            path = AGENTS[agent_id] / item["path"]
            assert path.stat().st_size < 200_000, path
            assert file_type(path.name) != "application/octet-stream", path
