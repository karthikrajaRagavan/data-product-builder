"""What a new workspace needs: the Setup screen's checks and fixes, gold following main after a merge, and the safety
rules around them (a merged request is never abandoned; a review build can't write into gold). No Databricks or GitHub:
both are replaced by fakes that record what was asked."""

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import update

from app import db, store
from app.builder import Builder
from app.engine import dbt, repo
from app.reconciler import Reconciler
from app.settings import Settings
from app.setup import STARTER, Setup
from app.states import Event, State

from .test_builder import ANA, FakeGitHub

TO_MERGED = (Event.DETAILS_COMPLETE, Event.APPROVE_CONTRACT, Event.MODEL_GENERATED, Event.PREVIEW_DONE,
             Event.APPROVE_MODEL, Event.PRECHECK_PASSED, Event.DEV_BUILD_SUCCEEDED, Event.PR_REQUESTED,
             Event.PR_RAISED, Event.PR_MERGED)


def merged(engine, details=None):
    request = store.create(engine, "TRIR per division", ANA, details)
    for event in TO_MERGED:
        request = store.move(engine, request["id"], event, ANA)
    return store.update_details(engine, request["id"], ANA, external={"pr_number": 9})


# --- a merged request waits for gold, however long ---------------------------------------------------------------

def test_a_merged_request_is_never_abandoned(engine):
    request = merged(engine)
    with engine.begin() as connection:
        connection.execute(update(db.requests).where(db.requests.c.id == request["id"])
                           .values(updated_at=db.now() - timedelta(days=40)))
    Reconciler(engine).run_once()
    assert store.get(engine, request["id"])["state"] == State.MERGED


# --- the review build can't write into gold -----------------------------------------------------------------------

@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "dbt_x"
    shutil.copytree(STARTER / "dbt_acme", folder)
    return folder


def recorded(monkeypatch, runner):
    calls = []
    monkeypatch.setattr(runner, "dbt", lambda folder, *args, schemas=None: calls.append((args, schemas)) or
                        type("Run", (), {"returncode": 0, "stdout": "Done. PASS=3 WARN=0 ERROR=0"})())
    return calls


def test_a_review_build_of_a_project_using_vars_overrides_the_gold_schema(project, monkeypatch, tmp_path):
    runner = dbt.Runner(work=tmp_path, target="local", schemas={"gold_schema": "products"})
    calls = recorded(monkeypatch, runner)
    assert runner.build(project, "gld_acme_trir", schema="review_acme_trir") == (True, "PASS=3 WARN=0 ERROR=0")
    assert calls[0][1] == {"gold_schema": "review_acme_trir"}


def test_a_review_build_that_cant_be_redirected_doesnt_run(project, monkeypatch, tmp_path):
    config = project / "dbt_project.yml"
    config.write_text(config.read_text().replace("\"{{ var('gold_schema', 'gold') }}\"", "gold_layer"))
    runner = dbt.Runner(work=tmp_path, target="local")
    calls = recorded(monkeypatch, runner)
    built, why = runner.build(project, "gld_acme_trir", schema="review_acme_trir")
    assert not built and "would have written into the real gold tables" in why and calls == []


def test_an_older_project_with_gold_written_out_is_pointed_at_the_configured_gold_schema(project, monkeypatch,
                                                                                         tmp_path):
    config = project / "dbt_project.yml"
    config.write_text(config.read_text().replace("\"{{ var('gold_schema', 'gold') }}\"", "gold"))
    runner = dbt.Runner(work=tmp_path, target="local", schemas={"gold_schema": "products"})
    recorded(monkeypatch, runner)
    runner.build(project, "gld_acme_trir")
    assert "+schema: products\n" in config.read_text()


# --- inputs come from the configured silver schema ----------------------------------------------------------------

def test_on_databricks_a_table_outside_the_silver_schema_is_refused(engine, tmp_path, monkeypatch):
    FakeGitHub().install(monkeypatch)
    builder = Builder(Settings(platform="local", catalog_source="databricks", dbt_target="local", warehouse_id="wh",
                               work_dir=tmp_path, github_repo="x/y", uc_catalog="acme_demo"), engine)
    request = store.create(engine, "TRIR", ANA)
    problems = builder.set_inputs(request["id"], ANA, ["other.silver.slv_acme_incidents"])["problems"]
    assert "isn't in acme_demo.silver" in problems[0]


def test_the_agent_is_told_the_source_tables_from_the_repo(engine, tmp_path, monkeypatch):
    FakeGitHub().install(monkeypatch)
    builder = Builder(Settings(platform="local", catalog_source="sample", dbt_target="local", work_dir=tmp_path,
                               github_repo="x/y"), engine)
    tables = {t["table"]: t for t in builder.source_tables()}
    assert tables["slv_hse_incidents"]["domain"] == "hse" and tables["slv_hse_incidents"]["holds"]
    request = store.create(engine, "TRIR", ANA)
    assert builder.facts(request["id"])["source_tables"]


# --- gold follows main --------------------------------------------------------------------------------------------

class Warehouse:
    """Stands in for gold: table properties, and every statement run."""

    def __init__(self):
        self.properties, self.statements = {}, []

    def sql(self, statement, what):
        self.statements.append(statement)
        if statement.startswith("show tblproperties"):
            table = statement.rsplit(".", 1)[-1]
            if table not in self.properties:
                from app.warehouse import QueryFailed
                raise QueryFailed("TABLE_OR_VIEW_NOT_FOUND")
            return [["dpb.source_hash", self.properties[table]]]
        if statement.startswith("alter table") and "set tblproperties" in statement:
            table = statement.split()[2].rsplit(".", 1)[-1]
            self.properties[table] = statement.split("'")[3]
        return []


@pytest.fixture
def gold(engine, tmp_path, monkeypatch):
    main = tmp_path / "main" / "dbt_acme"
    shutil.copytree(STARTER / "dbt_acme", main)
    product = main / "models/gold/trir"
    product.mkdir(parents=True)
    (product / "gld_acme_trir.sql").write_text("select 1 as trir")
    (product / "gld_acme_trir.odcs.yaml").write_text("schema: [{name: gld_acme_trir, properties: [{name: trir}]}]")
    (product / "acme-trir.odps.yaml").write_text("id: acme-trir")
    builder = Builder(Settings(platform="local", catalog_source="sample", dbt_target="databricks", warehouse_id="wh",
                               work_dir=tmp_path / "work", github_repo="x/y", uc_catalog="acme_demo",
                               gold_schema="products"), engine)
    products = [{"id": "acme-trir", "gold": "gld_acme_trir", "dbt_project": "dbt_acme", "status": "active",
                 "folder": "models/gold/trir", "odps_path": "models/gold/trir/acme-trir.odps.yaml", "versions": []}]
    monkeypatch.setattr(builder.lifecycle, "catalogue", lambda: products)
    monkeypatch.setattr(builder.runner, "fetch", lambda project: main)
    builds = []
    outcome = {"ok": True}
    monkeypatch.setattr(builder.runner, "build", lambda folder, model, schema=None: builds.append((model, schema))
                        or ((True, "PASS=4") if outcome["ok"] else (False, "not_null_gld_acme_trir_division failed")))
    monkeypatch.setattr(builder.runner, "test_results", lambda folder: {"tests": 4, "passed": 4 if outcome["ok"] else 3,
                                                                        "failing": [] if outcome["ok"] else ["nn"]})
    fake = Warehouse()
    monkeypatch.setattr(builder.gold, "sql", fake.sql)
    builder.fake, builder.builds, builder.outcome, builder.main, builder.products = fake, builds, outcome, main, products
    return builder


def test_a_product_not_yet_in_gold_is_built_there_and_marked(gold):
    assert gold.gold.run_once() == [("acme-trir", "built")]
    assert gold.builds == [("gld_acme_trir", None)]          # into gold itself, not a review schema
    assert "products" in gold.gold.schema and gold.fake.properties["gld_acme_trir"]
    assert gold.gold.describe("acme-trir") == {"state": "live", "checks": "4 of 4"}


def test_a_product_already_built_from_main_isnt_built_again_even_after_a_restart(gold):
    gold.gold.run_once()
    gold.gold.status.clear()                                 # the app restarted: memory is gone, the table remembers
    assert gold.gold.run_once() == [] and len(gold.builds) == 1
    assert gold.gold.describe("acme-trir")["state"] == "live"


def test_a_merged_change_is_built_again(gold):
    gold.gold.run_once()
    (gold.main / "models/gold/trir/gld_acme_trir.sql").write_text("select 2 as trir")
    assert gold.gold.run_once() == [("acme-trir", "built")] and len(gold.builds) == 2


def test_a_failed_build_waits_for_its_files_to_change(gold):
    gold.outcome["ok"] = False
    assert gold.gold.run_once() == [("acme-trir", "failed")]
    assert gold.gold.run_once() == [] and len(gold.builds) == 1
    assert gold.gold.describe("acme-trir")["state"] == "failed"


def test_a_removed_product_is_left_for_an_admin(gold):
    gold.gold.run_once()
    gold.products.clear()
    gold.gold.run_once()
    assert gold.gold.describe("acme-trir")["state"] == "removed"
    assert not any(s.startswith("drop") for s in gold.fake.statements)


def test_the_request_goes_live_once_gold_has_caught_up_after_the_merge(gold, monkeypatch):
    request = merged(gold.engine, {"kind": "review", "product_id": "acme-trir"})
    merged_at = datetime.now(timezone.utc)
    monkeypatch.setattr(repo, "pull_request", lambda number: {"merged_at": merged_at.isoformat()})
    gold.gold.status["acme-trir"] = {"state": "live", "seen": merged_at - timedelta(minutes=1), "checks": "4 of 4"}
    assert gold.deployed(request) is None                    # that pass looked at main before the merge
    gold.gold.status["acme-trir"]["seen"] = merged_at + timedelta(seconds=5)
    assert gold.deployed(request) == (Event.PROD_DEPLOYED, {"checks": "4 of 4"})
    gold.gold.status["acme-trir"]["state"] = "failed"
    assert gold.deployed(request)[0] == Event.PROD_DEPLOY_FAILED


def test_a_removal_is_done_at_once(gold):
    request = merged(gold.engine, {"kind": "retire", "product_id": "acme-trir", "lifecycle": {"step": "remove"}})
    assert gold.deployed(request) == (Event.PROD_DEPLOYED, {"gold": "nothing to wait for"})


# --- the Setup screen ---------------------------------------------------------------------------------------------

@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv("DATABRICKS_CLIENT_ID", "app-sp-id")
    made = Setup(Settings(platform="databricks", warehouse_id="wh", uc_catalog="acme_demo", bronze_schema="raw",
                          silver_schema="clean", gold_schema="products", github_repo="her/data-products"))
    made.ran = []
    monkeypatch.setattr(made, "sql", lambda token, statement, what, seconds=120: made.ran.append(statement) or [])
    return made


def test_loading_the_sample_makes_bronze_tables_and_silver_views_in_the_configured_schemas(setup):
    setup.load_sample("token", "sample")
    creates = [s for s in setup.ran if s.startswith("create or replace table")]
    inserted = sum(s.count("\n(") for s in setup.ran if s.startswith("insert into"))
    assert len(creates) == 4 and all(s.startswith("create or replace table `acme_demo`.raw.") for s in creates)
    assert inserted == 5000 + 2500 + 31 + 575
    views = [s for s in setup.ran if s.startswith("create or replace view `acme_demo`.clean.")]
    assert len(views) == 4 and all("`acme_demo`.raw.brz_acme_" in v for v in views)
    assert any("set tags ('pii' = 'true')" in s for s in setup.ran)


def test_giving_the_app_access_grants_only_what_it_needs(setup):
    setup.grant_access("token", "access")
    assert setup.ran == [
        "grant USE CATALOG on CATALOG `acme_demo` to `app-sp-id`",
        "grant SELECT, USE SCHEMA on SCHEMA `acme_demo`.raw to `app-sp-id`",
        "grant SELECT, USE SCHEMA on SCHEMA `acme_demo`.clean to `app-sp-id`",
        "grant APPLY TAG, CREATE TABLE, MODIFY, SELECT, USE SCHEMA on SCHEMA `acme_demo`.products to `app-sp-id`",
        "grant APPLY TAG, CREATE TABLE, MODIFY, SELECT, USE SCHEMA on SCHEMA `acme_demo`.products_review to `app-sp-id`"]


def test_the_person_setting_it_up_can_read_the_data_products_the_app_builds(setup):
    setup.grant_access("token", "access", "jane@example.com")
    assert setup.ran[-2:] == ["grant SELECT, USE SCHEMA on SCHEMA `acme_demo`.products to `jane@example.com`",
                              "grant SELECT, USE SCHEMA on SCHEMA `acme_demo`.products_review to `jane@example.com`"]


def test_a_catalog_she_only_uses_leaves_one_line_for_its_owner(setup, monkeypatch):
    from app import warehouse
    def run(token, statement, what, seconds=120):
        if "on CATALOG" in statement:
            raise warehouse.QueryFailed("PERMISSION_DENIED: does not have MANAGE on Catalog")
        setup.ran.append(statement)
        return [["app-sp-id", p] for p in ("USE SCHEMA", "SELECT", "CREATE TABLE", "MODIFY", "APPLY TAG")] + \
            [["jane@example.com", "USE SCHEMA"], ["jane@example.com", "SELECT"]]
    monkeypatch.setattr(setup, "sql", run)
    setup.grant_access("token", "access", "jane@example.com")      # doesn't fail: the schemas are granted
    assert any("SCHEMA `acme_demo`.products" in s for s in setup.ran)
    monkeypatch.setattr(setup, "app_sees_catalog", lambda: False)
    result = setup.check_access("token", "jane@example.com")
    assert result["state"] == "todo" and "owner of the catalog acme_demo" in result["detail"]
    assert result["sql"] == "GRANT USE CATALOG ON CATALOG `acme_demo` TO `app-sp-id`;"
    monkeypatch.setattr(setup, "app_sees_catalog", lambda: True)   # once the owner has run it
    assert setup.check_access("token", "jane@example.com")["state"] == "ok"


def test_retiring_explains_the_30_day_retention_period(engine, tmp_path, monkeypatch):
    from datetime import date
    FakeGitHub().install(monkeypatch)
    builder = Builder(Settings(platform="local", catalog_source="sample", dbt_target="local", work_dir=tmp_path,
                               github_repo="x/y"), engine)
    retire_on = (date.today() + timedelta(days=30)).isoformat()
    request = merged(engine, {"kind": "retire", "product_id": "hse-trir",
                              "lifecycle": {"step": "deprecate", "retire_on": retire_on}})
    builder.reviewed(request["id"], Event.PR_MERGED)
    said = store.conversation(engine, request["id"])[-1]
    assert "30-day retention period, until" in said["text"] and said["card"]["title"] == "Retiring"
    assert "TRIR per division is now retiring" in said["text"]


def test_each_app_keeps_its_token_under_its_own_name(monkeypatch):
    monkeypatch.setenv("DATABRICKS_APP_NAME", "jane-dpb")
    monkeypatch.delenv("GITHUB_SECRET", raising=False)
    monkeypatch.setenv("DATABRICKS_CLIENT_ID", "f59515e9-cba1-47c0-a31a-024a51af4583")
    assert Settings().github_secret == "jane-dpb-f59515e9-github/github_token"
    monkeypatch.setenv("DATABRICKS_CLIENT_ID", "0a1b2c3d-0000-0000-0000-000000000000")   # the app made again
    assert Settings().github_secret == "jane-dpb-0a1b2c3d-github/github_token"


def test_on_databricks_wrong_settings_are_shown_in_setup_not_a_crash(monkeypatch):
    for name in ("GITHUB_REPO", "SERVING_ENDPOINT", "WAREHOUSE_ID"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(platform="databricks", catalog_source="databricks", dbt_target="databricks",
                        github_repo=Settings.EXAMPLE_REPO)
    settings.check()                                   # doesn't raise: the app starts and Setup says what to change
    found = " ".join(settings.problems())
    assert "GITHUB_REPO still has the example value" in found and "sql-warehouse" in found
    assert "serving-endpoint" in found
    from fastapi.testclient import TestClient
    from app.main import create_app
    client = TestClient(create_app(settings))
    who = {"x-forwarded-email": "jane@example.com"}
    steps = client.get("/api/setup", headers=who).json()["steps"]
    assert steps[0]["step"] == "settings" and steps[0]["state"] == "todo" and steps[0]["items"]
    assert all(s["state"] == "waiting" for s in steps[1:])            # nothing else runs until it's right
    assert client.post("/api/requests/x/chat", headers=who, json={"message": "hi"}).status_code in (404, 405)


def test_a_models_thinking_never_reaches_the_user():
    from app.chat import spoken
    assert spoken("OK\n</think>\n\nOK") == "OK"
    assert spoken("<think>plan the reply</think>**Lost days** is ready.") == "**Lost days** is ready."
    assert spoken("Plain answer.") == "Plain answer."


def test_the_model_is_called_where_its_kind_lives():
    assert Settings(serving_endpoint="system.ai.qwen35-122b-a10b").model_path == "/ai-gateway/mlflow/v1"
    assert Settings(serving_endpoint="databricks-qwen35-122b-a10b").model_path == "/serving-endpoints"


def test_a_missing_sql_scope_is_explained_in_plain_words(setup, monkeypatch):
    import databricks.sdk
    from app import warehouse
    monkeypatch.setattr(databricks.sdk, "WorkspaceClient", lambda: object())
    monkeypatch.setattr(warehouse, "run", lambda *a, **k: ([], [[1]]))
    def refuse(token, statement, what, seconds=120):
        raise warehouse.QueryFailed("Your query failed: Provided OAuth token does not have required scopes: sql")
    monkeypatch.setattr(setup, "sql", refuse)
    result = setup.check_warehouse("user-token")
    assert result["state"] == "todo" and "can't act as you" in result["detail"]
    assert any("scope sql" in item for item in result["items"]) and "client_id" not in str(result)


def test_a_token_is_tested_before_it_is_saved_and_never_echoed(setup, monkeypatch):
    with pytest.raises(HTTPException) as bad:
        setup.save_token("not a token")
    assert bad.value.status_code == 422
    monkeypatch.setattr(repo, "state", lambda with_token=None: (_ for _ in ()).throw(
        RuntimeError("GitHub said 401 to GET : Bad credentials")))
    with pytest.raises(HTTPException) as refused:
        setup.save_token("github_pat_" + "a" * 40)
    assert "wrong or expired" in refused.value.detail and "github_pat_" not in refused.value.detail
    saved = []
    monkeypatch.setattr(repo, "state", lambda with_token=None: "empty")
    import databricks.sdk
    monkeypatch.setattr(databricks.sdk, "WorkspaceClient", lambda: type("W", (), {"secrets": type("S", (), {
        "put_secret": staticmethod(lambda **kw: saved.append(kw))})})())
    assert setup.save_token("github_pat_" + "b" * 40) == {"saved": True}
    assert saved == [{"scope": "data-product-builder-appspid-github", "key": "github_token",
                      "string_value": "github_pat_" + "b" * 40}]


def test_the_starter_project_goes_into_an_empty_repo(setup, monkeypatch):
    first, commits = [], []
    monkeypatch.setattr(repo, "state", lambda with_token=None: "empty")
    monkeypatch.setattr(repo, "first_file", lambda path, text, message: first.append(path))
    monkeypatch.setattr(repo, "commit", lambda branch, changes, message: commits.append((branch, changes)))
    setup.add_starter(None, "repo")
    assert first == ["README.md"]
    branch, files = commits[0]
    assert branch == "main" and "kpi_library.yaml" in files and "dbt_acme/dbt_project.yml" in files
    assert not any(Path(p).suffix in (".duckdb", ".pyc") for p in files)


def test_steps_that_need_an_unready_step_wait_for_it(setup, monkeypatch):
    for name in ("settings", "warehouse", "model", "repo", "access", "sample", "usage"):
        monkeypatch.setattr(Setup, f"check_{name}", lambda self, token, *rest: {"state": "ok", "detail": "fine"})
    monkeypatch.setattr(Setup, "check_token", lambda self, token: {"state": "todo", "detail": "paste it"})
    monkeypatch.setattr(Setup, "check_schemas", lambda self, token: {"state": "todo", "detail": "none"})
    monkeypatch.setattr(Setup, "CHECKS", [(s, t, getattr(Setup, f"check_{s}"), n) for s, t, _, n in Setup.CHECKS])
    states = {s["step"]: s["state"] for s in setup.steps("token")["steps"]}
    assert states == {"settings": "ok", "warehouse": "ok", "model": "ok", "token": "todo", "repo": "waiting",
                      "schemas": "todo", "access": "waiting", "sample": "waiting", "usage": "ok"}
    assert setup.steps("token")["ready"] is False


def test_schema_names_must_be_plain():
    with pytest.raises(ValueError, match="GOLD_SCHEMA"):
        Settings(gold_schema="gold; drop table x").check()


def test_a_new_token_is_used_for_every_call_while_it_is_tested(monkeypatch):
    seen = []

    def call(method, path, body=None, raw=False, with_token=None):
        seen.append(with_token)
        if path == "":
            return {"size": 0}
        raise RuntimeError("GitHub said 409 to GET /git/ref/heads/main: Git Repository is empty.")
    monkeypatch.setattr(repo, "call", call)
    assert repo.state(with_token="new-token") == "empty" and seen == ["new-token", "new-token"]


def test_setup_makes_the_review_schema_next_to_gold(setup):
    setup.create_schemas("token", "schemas")
    made = [s for s in setup.ran if s.startswith("create schema")]
    assert made[-1] == "create schema if not exists `acme_demo`.products_review" and len(made) == 4
