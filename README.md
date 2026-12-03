# Plant Performance Analyst

Plant performance analysis for a multi-site **asphalt plant** business: KPIs against target, downtime Pareto and
MTBF / MTTR, fuel per tonne against aggregate moisture, binder and air-void control charts, cost per tonne, truck
load-out waits, and a short list of **findings with a dollar value per season**, ready to present to a plant manager.

Outputs are made for the tools plants already use: an **Excel workbook** with live SUMIFS formulas and pivot-ready
tables, a **Power BI project** (star schema, relationships, DAX measures), and a **one-page findings PDF**.

All data is fictional. *Northbridge Paving Materials*, its four plants, equipment and prices are invented; amounts are
in CAD.

![Overview](docs/screenshots/overview.png)

## What the analysis finds

The sample season (20 April to 20 November 2026, about 1.1 million tonnes) has four problems built in. The app finds
them from the data alone and puts a value on each:

| # | Plant | Finding | Evidence | Value per season |
|---|---|---|---|---|
| 1 | P03 River Road | **Binder giveaway**: mix runs richer than the design | QC binder +0.15 points vs design; 495 t extra binder; air voids low; QC pass rate 83% vs 93% | about $459k |
| 2 | P04 Westgate | **Trucks wait too long at load-out** in the morning peak | 39 min average wait before 9:00 on one lane; 2,300 truck hours above target | about $256k |
| 3 | P02 Eastside | **Baghouse failures come back after every repair** | Top Pareto item; 10 bag change-outs, fails again after a median 22 days; burner low-draft trips follow the same cycle | about $116k |
| 4 | P01 North Yard | **Wet aggregate after rain** drives up fuel per tonne | Open sand stockpile; +0.68 m³ gas per tonne per 1% moisture; slower on wet days | about $62k |

The [one-page findings PDF](docs/findings_one_page.pdf) is the version handed to a plant manager: KPI strip, the three
largest issues, evidence, $ estimate and recommended action.

## Screens

The app is organized by the question each part answers. A navy bar at the top holds the data source and the plants
and applies to every page; the sidebar groups the pages; every alert opens the page that explains it.

**Home**: the season at a glance, tinted by status against target, then one card per area with its headline KPI, a
trend chart, a green / amber / red status and the open alerts

![screen](docs/screenshots/overview.png)

**1 · Performance** (are the plants hitting their targets?): scorecard per plant, plant-vs-plant comparison, monthly trend

**2 · Reliability** (what stops the plants, and is the fix holding?): Pareto by equipment and reason, weekly trend,
MTBF / MTTR, repeat failures with repair cycles, root-cause notes

![screen](docs/screenshots/downtime.png)

**3 · Energy & Cost** (what drives gas use and cost per tonne?): gas per tonne vs moisture and mix temperature with
fitted slopes, rain vs moisture, cost per tonne by category

![screen](docs/screenshots/energy_and_cost.png)

**4 · Quality & Service** (is the mix in spec, and are trucks loaded fast?): individuals control charts for binder, air
voids and gradation against mix-design limits, Cpk, binder deviation by plant, truck wait by arrival hour

![screen](docs/screenshots/quality.png)

![screen](docs/screenshots/loadout.png)

**5 · Findings & Actions** (where is the money, and who is acting on it?): top opportunities with $ per season, evidence
and action, PDF and CSV download, corrective action log

![screen](docs/screenshots/findings.png)

**Settings & Data**: plain-language validation, fix rows in a grid with dropdowns, download the corrected workbook, exports

![screen](docs/screenshots/fix_data.png)

## Excel and Power BI

- **Excel workbook** (Export page, or `python scripts/make_reports.py`): a *KPI formulas* sheet that recalculates live
  with SUMIFS, COUNTIFS, AVERAGEIFS, SUMPRODUCT and INDEX/MATCH target lookups, with conditional formatting against
  target; KPI summary, monthly KPIs, Pareto with chart, MTBF / MTTR, cost per tonne with chart, quality, truck waits,
  findings; and the data as Excel tables (`tblDaily`, `tblDowntime`, `tblQC`, `tblLoadouts`, ...) ready for pivot tables.
- **Power BI** (`powerbi/`, rebuilt by `python scripts/export_powerbi.py`): star schema with five fact tables
  (production with energy, downtime, quality, cost, load-out) and four dimensions (plant with targets, date, equipment,
  mix), 13 relationships and 40 DAX measures (uptime, MTBF, MTTR, Pareto cumulative %, binder giveaway $, standby
  cost, targets). The semantic model is TMDL in a Power BI Project (`PlantPerformance.pbip`).
  [docs/powerbi-layout.md](docs/powerbi-layout.md) explains how to open it and lays out the six report pages.

## Run it

### Windows

In `D:\Project\plant-performance-analyst`: double-click `install_windows.bat` once (creates `.venv`, installs, runs
the tests), then `run_app.bat` to open the app in your browser.

### Any platform

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
streamlit run app/streamlit_app.py
pytest -q
```

Use your own data by uploading one workbook with a sheet per table (**Upload** in the top bar also offers the sample
workbook as a template) or one CSV per table.

## Data

Twelve tables: plants, equipment, mix designs, calendar with weather, daily production, energy, downtime events, QC
tests, truck load-outs, monthly costs, price list and KPI targets. [docs/sample-data.md](docs/sample-data.md) lists every
column, the KPI definitions and how each problem is built into the sample. The default sample also carries eight
deliberate typing errors so Data check and Fix data have something to find (`python scripts/generate_sample_data.py --clean`
leaves them out).

## Project layout

```
app/                 Streamlit app and shared look (ui_common.py)
src/plant_analyst/   sample data, schema and validation, analysis, Excel / PDF reports, Power BI export
powerbi/             Power BI Project and star-schema CSVs
samples/             sample data as CSVs and one workbook
docs/                data format, Power BI layout, findings PDF, screenshots
scripts/             generators and the pre-push sensitive-data check
tests/               pytest
```

## Part of a portfolio

This app joins two planning apps with the same look: **FlowLine Materials Planner** (clear-to-build, PO exceptions,
inventory) at [flowline-materials-planner.streamlit.app](https://flowline-materials-planner.streamlit.app) and
**ShopFloor Planner** (finite-capacity scheduling, SQDCC, downtime Pareto, countermeasures). Those two are built for
discrete make-to-order plants; this one is built for a continuous process measured in tonnes per hour.

## License

MIT. See [LICENSE](LICENSE).
