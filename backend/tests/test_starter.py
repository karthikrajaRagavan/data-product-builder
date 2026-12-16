"""The starter project the Setup screen puts in a new repo: every KPI in its library builds, end to end, on its own
sample data (real dbt on DuckDB, GitHub replaced by the starter folder), with every check passing."""

import shutil

import pytest
import yaml

from app import store
from app.builder import Builder
from app.engine import repo
from app.settings import Settings
from app.setup import STARTER

from .test_builder import ANA, tap

LIBRARY = yaml.safe_load((STARTER / "kpi_library.yaml").read_text())


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return tmp_path_factory.mktemp("starter")


@pytest.fixture
def builder(engine, work, monkeypatch):
    commits = []
    monkeypatch.setattr(repo, "projects", lambda: ["dbt_acme"])
    monkeypatch.setattr(repo, "head", lambda branch="main": "sha-starter")
    monkeypatch.setattr(repo, "download", lambda project, to: shutil.copytree(STARTER / project, to))
    monkeypatch.setattr(repo, "read", lambda path, ref="main": (STARTER / path).read_text()
                        if path == "kpi_library.yaml" else None)
    monkeypatch.setattr(repo, "open_pull_requests", lambda: [])
    monkeypatch.setattr(repo, "new_branch", lambda name: None)
    monkeypatch.setattr(repo, "commit", lambda branch, changes, message: commits.append(changes) or "sha")
    monkeypatch.setattr(repo, "raise_pull_request", lambda branch, title, body: {"number": 7, "url": "https://x/7"})
    built = Builder(Settings(platform="local", catalog_source="sample", dbt_target="local", work_dir=work,
                             github_repo="her/data-products"), engine)
    built.commits = commits
    return built


def sources(entry: dict) -> list[str]:
    parts = [entry.get("numerator"), entry.get("denominator")] + entry.get("measures", [])
    return sorted({f"acme_dev.silver.{part['source']}" for part in parts if part})


@pytest.mark.parametrize("entry", LIBRARY, ids=[e["name"] for e in LIBRARY])
def test_every_library_kpi_builds_with_its_checks_passing(builder, entry):
    request = store.create(builder.engine, f"{entry['title']} rate for the Acme safety team", ANA)
    rid = request["id"]
    assert "problems" not in builder.set_inputs(rid, ANA, sources(entry)), entry["name"]
    chosen = builder.choose_kpi(rid, ANA, entry["name"])
    assert "problems" not in chosen, chosen
    assert "problems" not in builder.set_output(rid, ANA, owner="Acme safety team", purpose="Compare divisions.")
    assert "card" in builder.contract_card(rid, ANA)
    model = builder.approve_contract(rid, ANA, tap(builder, rid, "Approve contract"))
    assert model["card"]["type"] == "model", model
    failing = [c["name"] for c in store.latest_version(builder.engine, rid, "model")["checks"] if not c["passed"]]
    assert not failing, failing
    receipt = builder.approve_model(rid, ANA, tap(builder, rid, "Approve model"))
    assert receipt["card"]["type"] == "receipt", receipt
    assert any(path.endswith(".odcs.yaml") for path in builder.commits[-1])
    store.release_claims(builder.engine, rid)


def lost_days_request(builder):
    rid = store.create(builder.engine, "Lost days per division per month for the Acme safety team", ANA)["id"]
    builder.set_inputs(rid, ANA, ["acme_dev.silver.slv_acme_working_hours"])
    builder.choose_kpi(rid, ANA, "lost_days")
    builder.set_output(rid, ANA, owner="Acme safety team", purpose="to track injury severity")
    return rid, builder.contract_card(rid, ANA)["card"]


def test_demo_flow_1_a_contract_edit_says_what_changed(builder):
    rid, first = lost_days_request(builder)
    assert "what_changed" not in first
    second = builder.edit(rid, ANA, {"owner": "Acme HSE leadership", "review_every": "3"})["card"]
    assert second["number"] == 2
    assert second["what_changed"] == ["Owner: Acme safety team → Acme HSE leadership",
                                      "Owner review (months): 6 → 3"]
    assert "- Owner: Acme safety team → Acme HSE leadership" in second["say"]
    assert any(f["previous"] and f["previous"] != f["text"] for f in second["files"])   # the contract, before and after
    store.release_claims(builder.engine, rid)


def test_demo_flow_2_a_model_change_marks_the_new_check_and_shows_the_contract(builder):
    rid, _ = lost_days_request(builder)
    builder.approve_contract(rid, ANA, tap(builder, rid, "Approve contract"))
    card = builder.request_model_change(rid, ANA, rules=[{"rule": "between", "column": "lost_days", "min": 0,
                                                          "max": 500}])["card"]
    assert card["what_changed"][0] == "Added check: Lost days is between 0 and 500"
    assert [c["name"] for c in card["checks"] if c.get("new")] == ["Lost days is between 0 and 500"]
    contract = next(f for f in card["files"] if f["path"].endswith(".odcs.yaml"))
    assert "lost_days < 0 or lost_days > 500" in contract["text"].lower() and contract["previous"]
    assert "**Lost days**" in card["say"] and "- Added check: Lost days is between 0 and 500" in card["say"]
    store.release_claims(builder.engine, rid)


def test_demo_flow_2b_ltifr_with_a_minimum_number_of_rows(builder):
    rid = store.create(builder.engine, "LTIFR per division per month for the Acme safety team", ANA)["id"]
    builder.set_inputs(rid, ANA, ["acme_dev.silver.slv_acme_incidents", "acme_dev.silver.slv_acme_working_hours"])
    assert "problems" not in builder.choose_kpi(rid, ANA, "ltifr")
    builder.set_output(rid, ANA, owner="Acme safety team", purpose="to compare lost-time injuries across divisions")
    builder.contract_card(rid, ANA)
    builder.approve_contract(rid, ANA, tap(builder, rid, "Approve contract"))
    card = builder.request_model_change(rid, ANA, rules=[{"rule": "min_rows", "min": 50}])["card"]
    new = [c for c in card["checks"] if c.get("new")]
    assert len(new) == 1 and new[0]["passed"], card["checks"]
    store.release_claims(builder.engine, rid)


def test_demo_flow_3_decline_closes_the_request(builder):
    rid = store.create(builder.engine, "Near-miss ratio per division per month for the Acme safety team", ANA)["id"]
    builder.set_inputs(rid, ANA, ["acme_dev.silver.slv_acme_incidents"])
    assert "problems" not in builder.choose_kpi(rid, ANA, "near_miss_ratio")
    builder.set_output(rid, ANA, owner="Acme safety team", purpose="to track reporting culture")
    builder.contract_card(rid, ANA)
    receipt = builder.decline(rid, ANA, tap(builder, rid, "Decline"), reason="Not needed this quarter")["card"]
    assert receipt["title"] == "Request closed" and "Nothing was built" in receipt["say"]


def test_an_edit_that_keeps_the_calculation_doesnt_say_it_changed(builder):
    rid, first = lost_days_request(builder)
    spec = dict(store.get(builder.engine, rid)["details"]["kpi"])
    card = builder.edit(rid, ANA, {"kpi": spec, "owner": "Acme HSE leadership"})["card"]
    assert card["what_changed"] == ["Owner: Acme safety team → Acme HSE leadership"]
    store.release_claims(builder.engine, rid)
