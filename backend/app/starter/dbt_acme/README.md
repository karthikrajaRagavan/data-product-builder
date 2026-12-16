# dbt_acme: Acme safety data (synthetic sample)

A small dbt project for testing the Data Product Builder with sample safety data for a fictional manufacturer, Acme Industrial. **All data is synthetic**: made by
`sample_data/generate_sample.py`; every company, plant and person is made up.

| Bronze (seeds) | Rows | Silver |
|---|---|---|
| `brz_acme_org_units` | 31 | `slv_acme_org_units`: the group, 5 divisions, 25 plants |
| `brz_acme_incidents` | 5,000 | `slv_acme_incidents`: one row per safety event, with injury / recordable / lost-time / near-miss flags |
| `brz_acme_working_hours` | 575 | `slv_acme_working_hours`: hours worked, injuries and lost days per plant per month |
| `brz_acme_measures` | 2,500 | `slv_acme_measures`: corrective actions, open or closed |

Jan 2025 to Nov 2026. Personal data: `reported_by_id` and `external_person_name` in `slv_acme_incidents`.
Gold models are made by the Data Product Builder (`gld_acme_<kpi>`), one pull request per data product.

Locally: `dbt seed && dbt build --exclude resource_type:seed` (DuckDB). On Databricks the bronze tables are loaded
into `<catalog>.<bronze schema>` from the seed files by the app's Setup screen.
