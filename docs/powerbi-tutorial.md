# Power BI step by step: Plant Performance dashboards

Nov 29, 2026 · Beginner tutorial for `powerbi/PlantPerformance.pbip`. Companion to [powerbi-layout.md](powerbi-layout.md).

## How to use this guide

By the end you will have a six-page Power BI report that shows how four asphalt plants (P01 to P04) perform, and that points at the four money problems in the data: wet sand burning extra gas at P01, baghouse failures at P02, binder overuse at P03, and morning truck waits at P04.

Every step follows the same pattern: **the concept** (what it is, in plain words), **the formula or clicks** (exactly what to do), and **the scenario** (why a plant manager would care). Do the steps in order; each one builds on the last. Plan on about two hours the first time.

Everything here uses files already in your project folder `D:\Project\plant-performance-analyst\powerbi\`:

| What | File | Used in |
| --- | --- | --- |
| Ready-made project (model + six empty pages) | `PlantPerformance.pbip` | Path A |
| The nine data tables | `data\*.csv` | Path B, and Path A loads them too |
| Every measure, ready to copy | `measures.dax` | Step 4 |
| The page layout this guide follows | `..\docs\powerbi-layout.md` | Step 6 |

Words you will see a lot: a **report** is the file with your pages; a **page** is one screen of charts; a **visual** is one chart, card or table on a page; a **measure** is a saved calculation such as "tonnes per run hour".

## Step 0: Install and open Power BI Desktop

**Concept.** Power BI Desktop is the free Windows app where you build reports. (The Power BI website, Power BI Service, is only for sharing them later; you do not need it to learn.)

**Clicks.**

1. Open the **Microsoft Store** on your PC, search **Power BI Desktop**, click **Get**. The Store version updates itself, which matters because `.pbip` projects need a recent version.
2. Start it. If it asks you to sign in, you can close that box; signing in is not needed to build reports on your own PC.
3. Check the version: **Help > About**. Anything from 2024 onward opens `.pbip` files without extra settings.
4. Learn the three views on the left edge. You will switch between them all the time:
   - **Report view** (bar chart icon): the canvas where you place visuals.
   - **Table view** (grid icon): look at the rows in a table, like Excel.
   - **Model view** (three linked boxes icon): see the tables and the lines (relationships) between them.
5. Learn the panes on the right in Report view: **Visualizations** (pick a chart type and drop fields into its wells), **Data** (your tables, columns and measures), and **Filters**.

**Scenario.** A plant manager asks "which plant is slowest this season?". In Report view you will answer that by picking a visual, dropping `plant_label` and `Tonnes per Run Hour` on it, and reading the bars.

## Step 1: Fact tables, dimension tables and the star schema

**Concept.** Your data is split into two kinds of tables.

- A **fact table** records things that happened, one row per event, with numbers you add up. Example: `fact_loadout` has one row per truck ticket (36,112 rows) with `wait_min` and `tonnes`.
- A **dimension table** describes the things those events are about, one row per thing, with labels and targets. Example: `dim_plant` has one row per plant (4 rows) with `plant_label`, `target_wait_min` and `standby_rate_cad_h`.

The facts sit in the middle and each one points out to the dimensions, so the picture looks like a star. That is why this design is called a **star schema**. When you click "P04 Westgate" on a plant slicer, the filter flows from `dim_plant` out to every fact table at once.

| Table | Kind | One row is | Rows | Example columns |
| --- | --- | --- | --- | --- |
| `dim_plant` | Dimension | a plant | 4 | plant_label, rated_tph, sand_storage, target_tph, target_wait_min |
| `dim_date` | Dimension | a day | 244 | date, month_name, week_start, rain_mm, weather |
| `dim_equipment` | Dimension | a machine | 41 | equipment_label, equipment_type, criticality |
| `dim_mix` | Dimension | a mix design | 3 | mix_name, binder_target_pct, binder_lower_pct, binder_upper_pct |
| `fact_production` | Fact | plant × day | 621 | tonnes_produced, run_hours, fuel_m3, aggregate_moisture_pct, binder_giveaway_t |
| `fact_downtime` | Fact | a stop | 368 | equipment_id, reason, minutes, is_failure, root_cause_note |
| `fact_quality` | Fact | a QC test | 2,116 | mix_id, binder_content_pct, air_voids_pct, passed |
| `fact_cost` | Fact | plant × month × category | 160 | month_start, cost_category, amount_cad |
| `fact_loadout` | Fact | a truck ticket | 36,112 | arrival_hour, wait_min, load_min |

**Rule of thumb.** Put fields from **dimensions** on axes, legends and slicers (plant, month, equipment). Put **measures** built on facts in the values (tonnes, minutes, cost). If you ever drag a raw fact column like `wait_min` onto a chart, Power BI will sum it, which is usually wrong for a wait time; a measure lets you say "average" on purpose.

**Scenario.** "Do trucks wait longer at P04?" needs `wait_min` from the fact table, split by `plant_label` from the dimension table. The relationship between them (next steps) is what lets those two meet on one chart.

## Step 2: Get the data in (Path A or Path B)

Try **Path A** first; it takes five minutes because the tables, relationships and all 40 measures are already built. If it will not open, use **Path B**, which builds the same model by hand and teaches you more.

### Path A: open the ready project

**Concept.** A `.pbip` (Power BI Project) is a report saved as a folder of text files instead of one `.pbix` file. Yours was generated by `scripts/export_powerbi.py`. The `DataFolder` parameter tells it where the CSVs live; it is set to `D:\Project\plant-performance-analyst\powerbi\data`.

1. In File Explorer go to `D:\Project\plant-performance-analyst\powerbi\` and double-click `PlantPerformance.pbip` (or in Power BI Desktop: **File > Open report > Browse reports**, set the file type to *Power BI project files (\*.pbip)*).
2. If an older version refuses, turn on **File > Options and settings > Options > Preview features > Power BI Project (.pbip) save option**, restart, and try again.
3. A yellow bar may say the data needs refreshing. Click **Refresh** on the Home ribbon. You should see nine tables in the Data pane.
4. If you moved the project folder: **Home > Transform data > Edit parameters**, set **DataFolder** to the folder that holds the CSVs (no trailing backslash), click **OK**, then **Apply changes**.
5. Check it worked: go to Table view, click `fact_loadout`, and look at the bottom-left row count; it should be about 36,112.
6. **File > Save**. Desktop adds a few of its own files (such as `.pbi\localSettings.json` and `cache.abf`); that is normal.

You now have six empty pages named Overview, Downtime, Energy and cost, Quality, Load-out and Findings. Skip to Step 3 to look at the relationships, then Step 4 to read the measures.

### Path B: build from scratch with the CSVs

**Concept.** "Get data" connects to a file and opens **Power Query**, a cleaning tool where you check each column's type before loading. Types matter: a date stored as text cannot be put on a time axis, and a number stored as text cannot be summed.

1. Open Power BI Desktop and start a **Blank report**.
2. **Home > Get data > Text/CSV**. Pick `powerbi\data\dim_plant.csv`. In the preview check that the headers look right, then click **Transform Data** (not Load) so you can check types.
3. In Power Query, look at the small icon left of each column header: `ABC` = text, `123` = whole number, `1.2` = decimal, a calendar = date. Fix any wrong one by clicking the icon and choosing the right type. Watch these:
   - `date`, `month_start`, `week_start` must be **Date**. If dates show as errors, right-click the column > **Change Type > Using Locale** > Date, English (United States).
   - `plant_id`, `equipment_id`, `mix_id`, `ticket_id` must be **Text**.
   - `is_failure`, `passed`, `binder_ok`, `wet_day`, `arrival_hour` should be **Whole number**.
4. Repeat **New Source > Text/CSV** inside Power Query for the other eight files: `dim_date`, `dim_equipment`, `dim_mix`, `fact_production`, `fact_downtime`, `fact_quality`, `fact_cost`, `fact_loadout`. Keep the table names exactly as the file names; the measures refer to them.
5. Click **Close & Apply**. The load takes a few seconds (`fact_loadout` is 2 MB).
6. Mark the date table: in Table view select `dim_date`, then **Table tools > Mark as date table**, choose the `date` column. This tells Power BI that `dim_date` is the calendar.
7. Sort month names correctly: in Table view click `dim_date[month_name]`, then **Column tools > Sort by column > month**. Without this, months sort alphabetically (Apr, Aug, Jul...).
8. Save as `PlantPerformance_manual.pbix` next to the `.pbip` so the two do not overwrite each other.

Next: relationships (Step 3) and measures (Step 4). In Path B you create both yourself.

**Scenario.** If the P04 morning wait chart later shows one giant bar for every hour, the usual cause is a type problem from this step, such as `arrival_hour` loaded as text.

## Step 3: Relationships in Model view

**Concept.** A **relationship** is a line between a column in a dimension (the "one" side, each value appears once) and the matching column in a fact (the "many" side, values repeat). `dim_plant[plant_id]` has P01 once; `fact_loadout[plant_id]` has P01 thousands of times. The arrow on the line shows which way filters flow: from the dimension to the fact. Keep every arrow **single direction**; two-way arrows cause confusing double counting.

Your model has 13 relationships (from `relationships.tmdl`):

| Fact column (many) | Dimension column (one) |
| --- | --- |
| `fact_production[plant_id]`, `fact_downtime[plant_id]`, `fact_quality[plant_id]`, `fact_cost[plant_id]`, `fact_loadout[plant_id]` | `dim_plant[plant_id]` |
| `fact_production[date]`, `fact_downtime[date]`, `fact_quality[date]`, `fact_loadout[date]` | `dim_date[date]` |
| `fact_cost[month_start]` | `dim_date[date]` (cost is monthly, so it joins on the first day of each month) |
| `fact_downtime[equipment_id]` | `dim_equipment[equipment_id]` |
| `fact_quality[mix_id]`, `fact_loadout[mix_id]` | `dim_mix[mix_id]` |

`dim_equipment` also has a `plant_id` column but is **not** joined to `dim_plant`, on purpose. If it were, there would be two routes from plant to downtime and Power BI would refuse or guess. Always use `dim_plant[plant_label]` for plant slicers.

**Path A:** open Model view and just check the lines match the table. **Path B:** create them:

1. Go to Model view. Drag boxes so the five facts are in the middle and the four dimensions around them.
2. Power BI may already have auto-detected some lines. Delete any that are not in the table above (right-click the line > Delete).
3. To create one, drag `plant_id` from `dim_plant` onto `plant_id` in `fact_production`. In the dialog check: **Cardinality** = Many to one (or One to many), **Cross filter direction** = Single, **Make this relationship active** ticked. Click OK.
4. Repeat for all 13 rows. For `fact_cost`, drag `dim_date[date]` onto `fact_cost[month_start]`.
5. Hide key columns in facts so nobody drags them onto charts: right-click `plant_id` in each fact > **Hide in report view**.

**Scenario.** You add a slicer on `dim_date[month_name]` and pick "Jun". Because `dim_date` connects to all five facts, the downtime Pareto, the cost bars and the truck waits all switch to June together. If one chart does not change, its relationship is missing.

## Step 4: Measures with DAX, explained in plain words

**Concept.** A **measure** is a named formula written in **DAX** (Data Analysis Expressions). It does not store a number; it recalculates for whatever is filtered. The same `Tonnes per Run Hour` shows one number for the whole company, then the P03 number when you click P03, then the June P03 number when you also pick June. This "recalculate inside the current filter" idea is called **filter context**, and it is the single most important idea in Power BI.

**How to create one (Path B).** In the Data pane, right-click `fact_production` > **New measure**. The formula bar opens. Paste a formula from `powerbi\measures.dax` (one measure at a time, starting at the name, e.g. `Tonnes = SUM(fact_production[tonnes_produced])`), press Enter. Then in **Measure tools** set the format: Percentage for `%` measures, Decimal with 1 or 2 places for the rest. Path A already has all 40.

Create them in the order below, because later measures reuse earlier ones (a name in square brackets like `[Tonnes]` means "use that measure").

### The six DAX building blocks you will meet

| Function | Plain meaning |
| --- | --- |
| `SUM(t[col])` | Add up a column for the filtered rows. |
| `AVERAGE(t[col])` | Simple average of a column. |
| `COUNTROWS(t)` | How many rows survive the filter (tests, loads, stops). |
| `DIVIDE(a, b)` | a ÷ b, but returns blank instead of an error when b is 0. Always use it instead of `/` for ratios. |
| `CALCULATE(expr, filter)` | Work out `expr` with an extra filter added, e.g. only rows where `is_failure = 1`. |
| `SUMX(t, row formula)` | Go row by row, work out the formula on each row, then add the results. Use it when you must multiply two columns first. |

### Production and energy (scenario: P01 wet sand burns extra gas)

| Measure | Formula | In plain words |
| --- | --- | --- |
| Tonnes | `SUM(fact_production[tonnes_produced])` | Total asphalt made. |
| Run Hours | `SUM(fact_production[run_hours])` | Hours the plant was actually producing. |
| Scheduled Hours | `SUM(fact_production[scheduled_hours])` | Hours the plant was planned to run. |
| Tonnes per Run Hour | `DIVIDE([Tonnes], [Run Hours])` | Speed of the plant while it runs (TPH). |
| Fuel m3 | `SUM(fact_production[fuel_m3])` | Natural gas burned. |
| Fuel per Tonne | `DIVIDE([Fuel m3], [Tonnes])` | Gas per tonne; the key energy KPI. |
| Avg Moisture % | `DIVIDE(SUMX(fact_production, [aggregate_moisture_pct] * [tonnes_produced]), [Tonnes]) / 100` | Weighted average moisture: a 3,000 t day counts more than a 500 t day. Divided by 100 so it formats as a percent. |
| Wet Days | `SUM(fact_production[wet_day])` | Days flagged wet (the column is 1 or 0, so the sum is a count). |

Why weighted? A plain `AVERAGE` would let a short, wet half-day count as much as a full dry day. Weighting by tonnes gives the moisture the dryer actually had to heat.

**Scenario.** P01 stores sand in an open stockpile (`dim_plant[sand_storage]`). After rain, moisture rises, the dryer burns more gas, and `Fuel per Tonne` goes over `Target Fuel per Tonne` (7.0). The data shows about +0.68 m³ of gas per tonne for each 1% of moisture, worth about $62k a season.

### Downtime (scenario: P02 baghouse keeps failing)

| Measure | Formula | In plain words |
| --- | --- | --- |
| Downtime Minutes | `SUM(fact_downtime[minutes])` | All stop minutes, any cause. |
| Downtime Hours | `[Downtime Minutes] / 60` | Same, in hours. |
| Equipment Downtime Hours | `CALCULATE(SUM(fact_downtime[minutes]), fact_downtime[is_failure] = 1) / 60` | Only stops where a machine failed, not "waiting for trucks" or weather. |
| Failures | `CALCULATE(COUNTROWS(fact_downtime), fact_downtime[is_failure] = 1)` | Number of breakdowns. |
| MTTR min | `DIVIDE([Equipment Downtime Hours] * 60, [Failures])` | Mean Time To Repair: average minutes per breakdown. High = each failure is long. |
| MTBF h | `DIVIDE(CALCULATE([Run Hours], KEEPFILTERS(TREATAS(VALUES(dim_equipment[plant_id]), dim_plant[plant_id]))), [Failures])` | Mean Time Between Failures: run hours of that machine's plant divided by its failures. Low = it breaks often. The `TREATAS` part borrows the plant of the machine you are looking at, because `dim_equipment` is not joined to `dim_plant`. |
| Uptime % | `1 - DIVIDE([Equipment Downtime Hours], [Scheduled Hours])` | Share of planned time the plant was not broken down. |
| Downtime Cumulative % | `VAR cur = [Downtime Minutes] VAR tbl = ADDCOLUMNS(ALLSELECTED(dim_equipment[equipment_label]), "m", [Downtime Minutes]) RETURN DIVIDE(SUMX(FILTER(tbl, [m] >= cur), [m]), SUMX(tbl, [m]))` | For the Pareto line. It builds a list of every machine with its minutes, then adds up all machines at least as bad as this one and divides by the grand total. Reading left to right, the line climbs to 100%. |

`VAR` just names an in-between result so the formula reads in steps. `ALLSELECTED` means "every machine still allowed by the slicers", so the Pareto respects the plant and month you picked.

**Scenario.** On the Pareto, `P02-BGH` (the P02 baghouse) is the first bar. Its MTBF is short: after 10 bag change-outs it fails again after a median of about 22 days. That points at a root cause the repairs are not fixing, worth about $116k a season.

### Quality (scenario: P03 uses too much binder)

| Measure | Formula | In plain words |
| --- | --- | --- |
| QC Tests | `COUNTROWS(fact_quality)` | Number of lab tests. |
| QC Pass Rate | `DIVIDE(SUM(fact_quality[passed]), [QC Tests])` | Share of tests that passed every check. |
| Avg Binder % | `AVERAGE(fact_quality[binder_content_pct])` | Average binder (bitumen) in the mix. |
| Avg Binder Deviation | `AVERAGE(fact_quality[binder_dev])` | Average gap between tested binder and the mix design target. Positive = too rich. |
| Avg Air Voids % | `AVERAGE(fact_quality[air_voids_pct])` | Air left in the compacted sample. Too low often means too much binder. |
| Binder Out of Spec % | `1 - DIVIDE(SUM(fact_quality[binder_ok]), [QC Tests])` | Share of tests where binder was outside the limits. |
| Binder Giveaway t | `SUM(fact_production[binder_giveaway_t])` | Tonnes of binder used above the design amount. |
| Binder Giveaway CAD | `SUMX(fact_production, [binder_giveaway_t] * [binder_price])` | Each day's extra tonnes × that day's binder price, added up. SUMX is needed because price changes by day. |
| Binder Over Design % | `DIVIDE([Binder Giveaway t], [Tonnes])` | Extra binder as a share of tonnes made. |

**Scenario.** P03 tests run about +0.15 points above design, air voids are low, and the pass rate is 83% versus 93% at the other plants. That is about 495 t of extra binder, roughly $459k a season, the largest finding.

### Cost

| Measure | Formula | In plain words |
| --- | --- | --- |
| Total Cost CAD | `SUM(fact_cost[amount_cad])` | All cost categories added. |
| Cost per Tonne | `DIVIDE([Total Cost CAD], [Tonnes])` | Cost per tonne made. Works across two fact tables because both share `dim_plant` and `dim_date`. |

### Load-out (scenario: P04 morning truck waits)

| Measure | Formula | In plain words |
| --- | --- | --- |
| Loads | `COUNTROWS(fact_loadout)` | Truck tickets. |
| Avg Truck Wait min | `AVERAGE(fact_loadout[wait_min])` | Average minutes a truck waited before loading. |
| Loads Waiting Over 20 min % | `DIVIDE(CALCULATE(COUNTROWS(fact_loadout), fact_loadout[wait_min] > 20), [Loads])` | Share of trucks that waited more than 20 minutes. |
| Truck Hours Over Target | `SUMX(fact_loadout, MAX(0, [wait_min] - RELATED(dim_plant[target_wait_min]))) / 60` | For each ticket, minutes waited beyond the plant's 10-minute target (never below 0), added and turned into hours. `RELATED` fetches the target from the plant row linked to that ticket. |
| Standby Cost CAD | `SUMX(fact_loadout, MAX(0, [wait_min] - RELATED(dim_plant[target_wait_min])) / 60 * RELATED(dim_plant[standby_rate_cad_h]))` | The same extra hours × the $110/h standby rate paid to haulers. |

**Scenario.** P04 has only one load-out lane (`dim_plant[loadout_lanes]` = 1). Before 9:00 the average wait is about 39 minutes, adding up to about 2,300 truck hours above target, roughly $256k a season.

### Targets

`Target TPH`, `Target Fuel per Tonne`, `Target Uptime`, `Target QC Pass`, `Target Cost per Tonne` and `Target Wait min` all use `AVERAGE(dim_plant[target_...])`. With one plant selected that is simply its target; with all plants it is their average. The ones ending `/ 100` turn 95 into 95% so they compare with the `%` measures. `TPH vs Target = [Tonnes per Run Hour] - [Target TPH]` shows the gap.

**Check your measures.** Put a **Card** on a blank page with `Tonnes`, then a slicer on `plant_label`. Click each plant: the card must change. If it does not, a relationship is missing.

## Step 5: Choose the right visual for each question

**Concept.** Pick the visual from the question, not from what looks nice. Each question below is one you will answer on a page in Step 6.

| Question shape | Visual | Example from this data | Wells to fill |
| --- | --- | --- | --- |
| "What is the one number?" | **Card** | Uptime % this season | Fields: the measure |
| "How does it change over time?" | **Line chart** | Tonnes per Run Hour by month, one line per plant | X-axis: `dim_date[month_start]`; Y: measure; Legend: `plant_label` |
| "Which item is biggest?" | **Bar / column chart**, sorted | Downtime Hours by equipment | X: `equipment_label`; Y: measure |
| "Which few causes make most of the loss?" | **Line and clustered column** (Pareto) | Downtime Hours bars + Cumulative % line | X: label; Column y: measure; Line y: Cumulative % |
| "How does each plant score on many KPIs?" | **Matrix** | Scorecard of six KPIs vs targets | Rows: `plant_label`; Values: measures |
| "Are two numbers linked?" | **Scatter** | Moisture vs Fuel per Tonne | X, Y: measures; Values (details): `date` |
| "Show me the actual records" | **Table** | Root-cause notes | Columns: fields |
| "Let me choose what to look at" | **Slicer** | Plant and month pickers | Field: `plant_label` or `month_name` |

Three habits that make dashboards readable:

1. **Cards on top, detail below.** A manager reads the top row in five seconds; the charts underneath explain why.
2. **Always show the target.** A number without a target cannot be judged. Use the matching `Target ...` measure as a card reference label, a line, or a conditional colour.
3. **One colour meaning.** Navy `#1F3A5F` for actuals, red `#C53030` for targets, and the same colour for each plant on every page (P01 `#1F3A5F`, P02 `#2B6CB0`, P03 `#2C7A7B`, P04 `#805AD5`).

**How to place any visual (the same every time).**

1. In Report view click an empty spot of the canvas (so nothing is selected).
2. Click the visual's icon in **Visualizations**. An empty box appears.
3. Drag fields from the **Data** pane into the wells (X-axis, Y-axis, Legend...) shown under the icons.
4. Click the paintbrush (**Format visual**) to change titles, colours, data labels.
5. Drag the box edges to size it. Hold **Ctrl** and click two visuals, then **Format > Align** to line them up.

## Step 6: Build the six dashboard pages

Build the Overview page fully first; then copy its header to the other pages. Path A already has the six pages; in Path B add them with the **+** tab at the bottom and double-click each tab to rename it.

### 6.0 The page header (do once, then copy)

1. Page size: click an empty spot, **Format page > Canvas settings > Type: 16:9**.
2. Title: **Insert > Text box**, type "Plant Performance: Overview", size 20, top left.
3. Plant slicer: click **Slicer** in Visualizations, drag `dim_plant[plant_label]` into **Field**. In Format visual > **Slicer settings > Style: Tile** (buttons). Under **Selection**, turn on **Multi-select with Ctrl**. Put it across the top.
4. Month slicer: another **Slicer** with `dim_date[month_name]`, style **Dropdown**. (If months come out alphabetical, redo the *Sort by column* in Step 2.7.)
5. Make every page use the same picks: select both slicers, **View > Sync slicers**, tick every page in both columns.
6. Copy: select title + both slicers, **Ctrl+C**, go to the next page, **Ctrl+V**, choose "Sync" if asked. Edit the title text.

### 6.1 Overview: "How is each plant doing against target?"

**Cards.**

1. Click **Card**, drag `Tonnes per Run Hour` into **Fields**.
2. Format visual > **Callout value**: 1 decimal. Turn on **Reference labels**, add `Target TPH` as the reference value. The card now shows actual with the target under it.
3. Ctrl+C / Ctrl+V the card five times and swap the measure: `Uptime %` (ref `Target Uptime`), `Fuel per Tonne` (`Target Fuel per Tonne`), `Cost per Tonne` (`Target Cost per Tonne`), `QC Pass Rate` (`Target QC Pass`), `Avg Truck Wait min` (`Target Wait min`). Line them up in one row.

**Scorecard matrix.**

1. Click **Matrix**. Drag `dim_plant[plant_label]` to **Rows**. Drag the six KPIs and their six targets to **Values**, each KPI next to its target.
2. Colour the KPI cells: in the Values well click the arrow on `Uptime %` > **Conditional formatting > Background color**. Rules compare to fixed numbers, so first create a helper measure: `Uptime OK = IF([Uptime %] >= [Target Uptime], 1, 0)`. Then in the dialog set Format style **Rules**, *What field should we base this on?* `Uptime OK`, rule "If value = 1 then green #C6F6D5", and add a rule "If value = 0 then red #FED7D7".
3. Repeat with a helper for each KPI. Watch the direction: higher is better for TPH, Uptime and QC Pass (`>=`); lower is better for Fuel, Cost and Wait (`<=`). Example: `Wait OK = IF([Avg Truck Wait min] <= [Target Wait min], 1, 0)`.

**Uptime vs target chart.** Click **Line and clustered column chart**. X-axis `plant_label`, Column y-axis `Uptime %`, Line y-axis `Target Uptime`. Colour the columns navy and the line red.

**Speed trend.** Click **Line chart**. X-axis `dim_date[month_start]` (if it splits into Year/Quarter/Month, click the arrow on the field and pick `month_start` instead of *Date Hierarchy*). Y-axis `Tonnes per Run Hour`. Legend `plant_label`. Set plant colours under **Format > Lines > Colors**.

**Scenario.** The scorecard shows red cells in four places: P01 fuel, P02 uptime, P03 QC pass, P04 wait. Those are the four findings, and the next four pages each explain one.

### 6.2 Downtime: "Which machines cost the most time, and why?" (P02 baghouse)

**Equipment Pareto.**

1. Click **Line and clustered column chart**. X-axis `dim_equipment[equipment_label]`. Column y-axis `Downtime Hours`. Line y-axis `Downtime Cumulative %`.
2. Sort: click **...** (More options) on the visual > **Sort axis > Downtime Hours**, then **Sort descending**.
3. Top 15: open the **Filters** pane, under this visual expand `equipment_label`, Filter type **Top N**, Show items **Top 15**, By value: drag `Downtime Hours`. Click **Apply filter**.
4. Format > **Secondary y-axis** on, so the % line has its own 0 to 100% scale.
5. Copy the chart, and in the copy replace the X-axis with `fact_downtime[reason]`. Now you see top causes as well as top machines.

**Weekly stacked column.** **Stacked column chart**: X-axis `dim_date[week_start]`, Y-axis `Equipment Downtime Hours`, Legend `plant_label`.

**Reliability table.** **Table** with `equipment_label`, `Failures`, `Equipment Downtime Hours`, `MTBF h`, `MTTR min`. Click the `Equipment Downtime Hours` header to sort.

**MTBF vs MTTR scatter.**

1. **Scatter chart**: Values (details) `equipment_label`, X-axis `MTBF h`, Y-axis `MTTR min`, Size `Equipment Downtime Hours`.
2. Format > **X-axis > Scale type: Log** so machines with very long MTBF do not squash the rest.
3. Read it: bottom-left = fails often but quick to fix (a reliability problem); top-right = rare but long (a repair problem). Big bubbles matter most.

**Root-cause notes.** **Table** with `fact_downtime[date]`, `equipment_id`, `reason`, `corrective_action`, `root_cause_note`. Filters pane > `root_cause_note` > Basic filtering > tick **Select all**, then untick **(Blank)**.

**Scenario.** Click P02 on the plant slicer. `P02-BGH` tops the Pareto, sits bottom-left on the scatter (short MTBF), and the notes show repeated bag change-outs. The action is a root-cause fix, not another bag change.

### 6.3 Energy and cost: "Does wet sand drive up gas use?" (P01)

**Moisture vs fuel scatter.**

1. **Scatter chart**: Values `dim_date[date]`, Legend `plant_label`, X-axis `Avg Moisture %`, Y-axis `Fuel per Tonne`.
2. Click the magnifier icon (**Analytics** pane, next to the paintbrush) > **Trend line** > On.
3. Read it: each dot is one plant-day; a line rising to the right means wetter days burn more gas per tonne.

**Rain and moisture.** **Line and clustered column chart**: X-axis `dim_date[date]`, Column y-axis `dim_date[rain_mm]` (click the field arrow, choose **Sum**), Line y-axis `Avg Moisture %`. In the Filters pane for this visual, set `plant_label` = P01 North Yard. You will see moisture jump a day after rain.

**Cost mix.** **Stacked column chart**: X-axis `plant_label`, Y-axis `Cost per Tonne`, Legend `fact_cost[cost_category]`.

**Binder card.** **Card** with `Binder Giveaway CAD`; add a second card beside it with `Binder Over Design %`.

**Scenario.** P01's dots sit higher on the right of the scatter than the covered-storage plants. With about +0.68 m³ gas per tonne per 1% moisture, a cover for the sand stockpile is the action, worth about $62k a season.

### 6.4 Quality: "Is the mix in spec?" (P03 binder)

**Control chart.**

1. **Line chart**: X-axis `fact_quality[date]`, Y-axis `fact_quality[binder_content_pct]`, set to **Average** (click the field arrow).
2. Filters pane, this visual: `plant_label` = P03 River Road and `fact_quality[mix_id]` = MIX-S12.
3. Analytics pane > **Constant line** > Add, value **5.0**, name "Lower limit", red dashed. Add **5.3** "Target" in grey and **5.6** "Upper limit" in red dashed. These come from `dim_mix` for MIX-S12 (`binder_lower_pct`, `binder_target_pct`, `binder_upper_pct`).
4. Read it: points should bounce around 5.3. If most points sit above it, the plant runs rich even while still "in spec".

**Deviation by plant.** **Clustered column chart**: X-axis `plant_label`, Y-axis `Avg Binder Deviation`. (Power BI has no built-in box plot; this column chart is the simple substitute.)

**Quality table.** **Table**: `plant_label`, `QC Tests`, `QC Pass Rate`, `Avg Binder Deviation`, `Avg Air Voids %`, `Binder Out of Spec %`.

**Scenario.** P03's column is clearly above zero (+0.15 points), its air voids are lowest, and its pass rate is 83%. Pair this with the `Binder Giveaway CAD` card filtered to P03 (about $459k) and you have the strongest case in the report.

### 6.5 Load-out: "When do trucks wait, and what does it cost?" (P04)

1. **Line chart**: X-axis `fact_loadout[arrival_hour]`, Y-axis `Avg Truck Wait min`, Legend `plant_label`. Make sure `arrival_hour` is not summed: click its arrow, choose **Don't summarize**.
2. **Clustered column chart**: X-axis `arrival_hour`, Y-axis `Loads`, Legend `plant_label`. This shows how many trucks arrive each hour.
3. Three **Cards**: `Truck Hours Over Target`, `Standby Cost CAD`, `Loads Waiting Over 20 min %`.
4. Optional: add `Target Wait min` to the line chart's Y-axis and colour it red to show the 10-minute target.

**Scenario.** P04's line spikes before 9:00 (about 39 minutes) exactly when the column chart shows the arrival peak, and P04 has one lane. Staggering hauler start times or adding a lane are the options; the standby card puts the cost at about $256k a season.

### 6.6 Findings: "What should the manager act on?"

1. Four **Cards**, each with a visual-level filter in the Filters pane:
   - `Binder Giveaway CAD`, filter `plant_label` = P03.
   - `Standby Cost CAD`, filter `plant_label` = P04.
   - `Equipment Downtime Hours`, filter `dim_equipment[equipment_id]` = P02-BGH.
   - `Fuel per Tonne`, filter `plant_label` = P01 (copy it and filter the copy to P02, P03, P04 to compare).
2. Under each card, **Insert > Text box** with three lines: the finding, the evidence, the action. Use the wording from the app's Findings tab or the README table.
3. Turn off the slicer effect on these cards so they never change: select the plant slicer, **Format > Edit interactions**, click the **None** icon above each card.
4. Save. To hand it over, **File > Export > Export to PDF**.

**Scenario.** This is the page you show first in a meeting: four numbers, four actions, with the other five pages as backup when someone asks "how do you know?".

## Troubleshooting

Whether the `.pbip` opens on your PC is not confirmed yet. If anything below happens, try the fix; if Path A still fails, switch to Path B, which needs nothing but the CSVs.

| What you see | Likely cause | Fix |
| --- | --- | --- |
| Double-clicking `.pbip` does nothing or opens Notepad | Power BI Desktop is old or not the default app | Install or update from the Microsoft Store, then **File > Open report** inside Desktop |
| "Unable to open document" or a TMDL / format error | Version too old for TMDL projects | Update Desktop; in older versions turn on the Power BI Project and TMDL preview features, restart |
| Tables load with errors, "Could not find file" | CSVs are not at `D:\Project\plant-performance-analyst\powerbi\data` | **Transform data > Edit parameters > DataFolder**, set the real path, Refresh |
| Dates show as errors or as text | Your Windows region reads 2026-04-01 differently | Power Query: right-click the column > **Change Type > Using Locale > Date, English (United States)** |
| A slicer does not change one chart | Missing or inactive relationship | Model view: check the 13 lines in Step 3; a dotted line is inactive, double-click it and tick **Make active** |
| Every bar shows the same number | Field from an unrelated table on the axis | Use dimension fields on axes (`dim_plant`, `dim_date`, `dim_equipment`, `dim_mix`) |
| Month axis reads Apr, Aug, Jul... | Text sort | `month_name` > **Sort by column > month** |
| Date axis shows Year / Quarter / Month | Auto date hierarchy | Click the field arrow in the well and choose the plain column, or **File > Options > Current file > Data load**, untick **Auto date/time** |
| A measure gives an error after pasting | Pasted two measures at once, or a table name differs | One measure per **New measure**; table names must match exactly (`fact_loadout`, not `fact_loadout (2)`) |
| A % shows as 0.95 | Format not set | Select the measure, **Measure tools > Format > Percentage** |
| Save warns about files in the folder | Desktop writes `.pbi\` files and `cache.abf` | Normal; keep them. Add `cache.abf` to `.gitignore` if you commit the project |

**Next steps once the pages work.** Re-run `python scripts/export_powerbi.py` after new data and click **Refresh** to see every page update. Then try a question of your own, such as "Which hauler waits longest at P04?" using `fact_loadout[hauler_id]` and `Avg Truck Wait min`.
