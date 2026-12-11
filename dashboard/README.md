# EnergyFlow Metabase dashboard

The project publishes only four dbt Gold tables to `data/metabase/energyflow_marts.duckdb`. Metabase mounts that directory read-only, so the dashboard cannot query Bronze or Silver source tables.

The DuckDB connector is a community plugin. The Metabase team lists DuckDB as community-maintained and not officially supported, so the project pins the plugin version and checks it when the container is built.

## First setup

1. Run the existing ingestion and `dbt build` commands so the Gold tables exist.
2. Run `python -m ingestion.publish_marts --env dev` to make the dashboard-only database.
3. Start the services with `./start.ps1` in PowerShell.
4. Open `http://localhost:3000` and complete Metabase's first-user setup.
5. Add a DuckDB database with the file `/data/energyflow_marts.duckdb`.
6. Create one SQL question from each file in `dashboard/queries/`, then add the questions to a dashboard named **EnergyFlow**.

## Questions and suggested charts

| SQL file | Business question | Chart |
| --- | --- | --- |
| `01_consumption_by_region.sql` | How does consumption change by region and time? | Line chart; date on the x-axis and region as the series. |
| `02_renewable_share.sql` | What share of production is renewable? | Line chart; date on the x-axis and percentage on the y-axis. |
| `03_temperature_consumption.sql` | How does temperature relate to consumption? | Scatter plot; temperature on x and consumption on y, colored by region. |

The final Metabase cards are created in the UI after an administrator completes the first-user setup. Their SQL is versioned here so the dashboard can be recreated consistently.
