📋 Solar & Electric Stats Project Plan
Software Development plan

## 1. Project Goal
- Create a Python application to import solar production and electricity consumption data
- Calculate statistics for the following items (per month and per year):
  - Imported energy (kWh)
  - Exported energy (kWh)
  - Produced energy (kWh)
  - Used energy from own production (kWh)
  - Cost of imported energy (kr)
  - Income of exported energy (kr)
  - Income equivalent for used energy from own production (kr) # Need 'spotpris' for comparison
  - Payback amount on solar system (kr)
  - more will be added later...
- Visualize the statistics calculated above in graphs
- Make all code as generic as possible for others to be able to use
- Documentation should include formats for all import documents, input values etc.
- Should we publish on Git?

**Language:** Python 3.x  
**IDE:** PyCharm  
**Key Libraries:** pandas (data handling), matplotlib / seaborn (graphing)

## 2. Current Status
**Status:** [Logic & Statistics Phase - Dataset Integration]  
**Last Updated:** 2026-01-26

## 3. Data Requirements

**Input Method:** CSV Files 
- `energy_data.csv` (Main Master File - Monthly)
- `energy_production_month.csv` (External Monthly Log)
- `google_sheet_dump.csv` (Raw Invoice Dump)
- `Solar_Energy_*.csv` (Raw 5-min Solar Logs - multiple years)
- `hourly_grid_data.csv` (Processed Hourly Import/Export)
- `energy_prices_hourly.csv` (Processed Hourly Spot Prices in EUR/kWh)

- **Strategy:** "Raw Fact Repository" (Derived metrics are calculated at runtime in the main program).

**Columns (Input Variables):**
* `year`, `month`: Dates

**⬇️ IMPORT (Buying):**
* `imported_kwh`: Energy bought from grid
* `network_fee_monthly_sek`: Fixed Grid Fee (SEK) - *Sums multiple entries for split months*
* `transfer_fee_rate_ore`: Variable Transfer Rate (Öre/kWh)
* `tax_rate_ore`: Energy Tax Rate (Öre/kWh)
* `power_contract_monthly_sek`: Fixed Supplier Fee (SEK)
* `spot_price_import_ore`: Buying Price Rate (Öre/kWh) - *Waterfall Detection*
* `invoice_import_total_sek`: **Reference Value** (Gross amount billed in SEK, excluding subsidies)
* `P1IP_Export_hourly.csv` (Hourly Export from Home Assistant)


**⬆️ EXPORT (Selling):**
* `exported_kwh`: Energy sold to grid
* `grid_gain_rate_ore`: Network Benefit Rate (Öre/kWh)
* `spot_price_export_ore`: Selling Price Rate (Öre/kWh)
* `invoice_export_total_sek`: **Reference Value** (Total amount credited in SEK)

**☀️ PRODUCTION & SUBSIDIES:**
* `energy_production_kwh`: Raw solar generation from external log (`energy_production_month.csv`)
* `govt_compensation_sek`: Government "Elstöd" (Separated for cost accuracy)

## 4. Development Roadmap
**Phase 1: Setup & Infrastructure**
- [x] Install Python & PyCharm
- [x] Create Project Folder Structure
- [x] Install required libraries (pandas, matplotlib)

**Phase 2: Data Import (The Foundation)**
- [x] Write script to read raw Data (CSV)
- [x] Clean/Convert data (Handling Öre vs SEK, Thousands separators, Swedish Minus signs)
- [x] Handle Multi-Era Invoice Formatting (2021–2025 logic)
- [x] Merge External Production Data
- [x] Validate data against Invoice Totals (Sanity Check)

**Phase 2.5: High-Resolution Data (Daily & Hourly)**
- [x] Create `import_daily_production.py` (Daily Solar Logs)
- [x] Create `import_hourly.py` (Hourly Export Logs from Home Assistant)
- [x] Create `import_solar_detailed.py` (Solar Data: 5-min resolution)
- [x] Create `import_spot_prices.py` (Hourly Pricing)
- [x] Create `import_exchange_rates.py` (Daily Currency Rates)

**Phase 3: Logic & Statistics**
- [x] Implement "Triple Merge" (Grid + Solar + Price + Currency)
- [x] Standardize 5-min Solar data to Hourly via `.resample()`
- [x] Implement Dynamic Rate Injection (Historical Tax/Transfer fees)
- [x] Export combined hourly results to `master_data.csv`

**Phase 4: Payback & Financial Modelling**
- [x] **AUDIT**: Fixed Summer Timezone shift (+1h). Verified Solar Noon alignment.
- [x] **RECONCILIATION**: Confirmed financial gap (~10% VAT).
- [x] **POLICY LOGIC**: Implemented "60-öringen" sunset clause (Ends 2025).
- [x] **HYBRID REPORTING**: Merged Invoice Data (2021-2022) with Sensor Data (2023+) for accurate ROI.
- [x] **PAYBACK TRACKER**: Implemented Break-Even Date prediction.
- [x] **GAP FIX**: Switched to Outer Join to preserve Solar Data during Grid outages.
- 
**Phase 5: Visualization (Graphs)**
- [x] Create `dashboard_interactive.py` using Plotly.
- [x] Plot: The Interactive Solar Clock (Hourly Heatmap).
- [x] Plot: Multi-Resolution Financial Dashboard (Hourly/Daily/Monthly/Yearly toggle).
- [x] Implement dual-axis logic (kWh on Left, SEK on Right).
- [x] Implement "Show/Hide" legend filtering for all metrics.
- [x] Integrate "60-öringen" tax reduction benefit trace into financial overlays.
- [x] Fix Y-Axis zero alignment mathematically using "Invisible Data Anchors" to bypass JS bugs.
- 
**Phase 6: Reporting & Refinement**
- [ ] Generate a text summary output
- [ ] (Optional) Export charts to PDF or HTML
- [ ] Code cleanup and commenting for learning

## 5. Session Log
* **Session 1:** Setup project, established the SDP, created CSV structure with "Invoice Mirror" strategy (Rates in Öre, Totals in SEK).
* **Session 2:** Implemented Yearly Summary logic and basic Graphing.
    * *Issue Fixed:* "Balance %" calculation error (was column swap).
    * *Issue Fixed:* Graph overlap. Switched to Side-by-Side bar chart using `numpy`.
    * *Data Import:** Created `import_batch.py` to parse Google Sheet dump. Successfully imported 2021-2024 data.
    * **Logic:** Updated `main.py` to handle negative numbers (`.abs()`) and compare "Calculated" vs "Real" costs.
    * **Visuals:** Implemented Side-by-Side Bar Chart (Energy) and Line Chart (Price Trends).
    * **Current Issue:** "Real Cost" is significantly lower than "Calculated Cost".
    * **Hypothesis:** The import script is likely grabbing "Belopp att betala" (Net Bill after solar deduction) instead of "Köpt från E.ON" (Gross Cost).
* **Session 3: Data Ingestion Overhaul**
    * *Refinement:* Implemented "Waterfall Search" for import prices to handle 4+ years of E.ON formatting changes.
    * *Fix:* Resolved floating-point math errors using `round(..., 2)`.
    * *Fix:* Robust export detection using space-insensitive volume matching.
    * *Logic:* Separated "Elstöd" from Gross Import Cost.
    * *Integration:* Merged `energy_production_month.csv` into the master dataset.
    * *Architecture:* Decided to keep `energy_data.csv` as "Raw Facts" only; moved derived metrics to the analysis layer.
* **Session 4: Granular Data & Timeframes**
    * **Daily Data:** Built `import_daily_production.py` to process `DD.MM.YYYY` formats and aggregate daily logs into monthly sums for validation.
    * **Hourly Data:** Started to construct `import_hourly.py` for Home Assistant logs.
    * **Logic (Delta):** Solved "Cumulative Counter" issue using `.diff()` to calculate hourly flow.
    * **Logic (Timezone):** Identified and fixed UTC ('Z') vs Swedish Time offset. Validated correction by identifying "Solar Noon" shift (11:00 UTC vs 13:00 Local).
    * **Financial Model:** Proposed "Export-Proxy" model to estimate self-consumption value for years with missing hourly data.
* **Session 5:** High-Resolution Architecture (ELT Strategy).
    * **Grid Data:** Created `import_hourly.py`. Solved "Cumulative Counter" issue using `.diff()` and fixed UTC vs Swedish Timezone mismatch. Implemented **Outer Join** to handle sensor gaps without losing data.
    * **Solar Data:** Created `import_solar_detailed.py` to batch process multiple `Solar_Energy_*.csv` files. Solved "Unit Row" error by filtering metadata lines.
    * **Performance:** Optimized solar data cleaning using vectorized `.round()`.
    * **Decision:** Keep Solar (5-min) and Grid (Hourly) files separate until runtime to preserve granularity.
* **Session 6:** Spot Price & Currency Ingestion.
    * **Spot Prices:** Implemented `errors='coerce'` to filter footer metadata. Standardized start-hour extraction.
    * **Currency:** Created `import_exchange_rates.py`. Implemented `ffill()` logic to handle weekend gaps in market data.
    * **Architecture:** Confirmed that all high-res inputs are now clean and ready for the Phase 3 "Triple Merge".
* **Session 7:** The Hourly Engine & Master Data Export.
    * **Logic:** Built `load_master_hourly_data` to merge all 4 high-res sources.
    * **Resampling:** Implemented 12-to-1 bucket sum for 5-min solar data using `resample('h')`.
    * **Financials:** Integrated dynamic historical tax/transfer rates into the hourly timeline.
    * **Data Export:** Added logic to save the final hourly calculations to `master_data.csv`.
* **Session 8:** Data Validation & Financial Modeling.
    * **Audit:** Discovered Inverter was using Winter Time (UTC+1) all year. Applied timezone patch to fix Summer production curves.
    * **Reconciliation:** Validated data against invoices; identified expected VAT discrepancy.
    * **Hybrid Logic:** Created a split-reporting engine. Uses **Monthly Invoices** for 2021-2022 (Top-Down) and **Hourly Sensors** for 2023-2026 (Bottom-Up) to recover missing historical value.
    * **ROI:** Implemented `SOLAR_SYSTEM_COST_SEK` and break-even prediction.
* **Session 9: Interactive Dashboard Development**
    * **Visualization:** Switched from `matplotlib` to `plotly` for the main dashboard to support interactivity.
    * **Logic:** Built a multi-resolution engine that pre-calculates Hourly, Daily, Monthly, and Yearly aggregates at runtime.
    * **Metrics:** Added financial overlays: Spot Price (converted from Öre to SEK), Hourly Savings, and Hourly Export Income.
    * **UI/UX:** Added bottom-mounted resolution buttons (`y=-0.4`) to prevent conflict with the Plotly range slider.
    * **UI/UX:** Standardized legend groups so toggling a metric (e.g., "Production") applies across all time resolutions.
    * **UI/UX:** Implemented unified hover tooltips with 2-decimal precision.
    * **Constraint:** Identified need to fix missing data gaps in `master_data.csv` (Sept/Oct 2025).
* **Session 10: Dashboard Refinement & Alignment Math**
    * **Bug Fix:** Attempted layout overrides for Y-axis zero-alignment, discovered major conflicts with Plotly's internal JavaScript `rangeslider` and `autorange` behavior.
    * **Logic (Invisible Anchors):** Invented a mathematical workaround by generating transparent data traces at precisely calculated ratios to force the auto-scaler to align the zeroes naturally without layout locks.
    * **Metrics:** Successfully integrated the `tax_reduction_benefit_sek` (60-öringen) into the interactive dashboard as a magenta trace (default hidden). Added to daily/monthly/yearly `sum` aggregation rules.
    * **Data Audit:** Confirmed the Sept-Oct 2025 missing data gap was correctly handled via the Phase 3b patching logic in `main.py`.
* **Session 11: Data Anomaly Eradication**
    * **2022 Era Fix:** Diagnosed the "100% Self-Usage" anomaly for 2022 as a missing-data artifact (Home Assistant sensors weren't active). Implemented "Historical Invoice Injection" in Phase 3b to distribute true monthly invoice totals across solar profiles.
    * **Micro-Spikes Fix:** Addressed >14 kWh impossible spikes by implementing a physics-based constraint for the Smart Robin Hood redistributor (3 Phases * 230V * 25A / 1000 * 80% Load Factor = 13.8 kWh limit).
* **Session 12: Performance Optimization**
    * Implemented Hybrid SVG/WebGL rendering.
    * Reduced browser lag while preserving range-slider functionality.
    * Updated Project Goals to include Open Source and Generic Documentation.


## 6a. Known Constraints
* **July 2021:** Unusual grid fee formatting; requires manual verification if results deviate.
* **Production Sync:** Exported energy must be less than or equal to production for valid self-consumption math.
* **Hourly Data Gaps:** The Home Assistant data contains time gaps (e.g., server downtime). 
  * *Strategy:* Implement interpolation/resampling logic in `import_hourly.py` to estimate missing values rather than dropping them.
  * *Strategy:* Current script drops empty rows; future update will implement interpolation.
* **Solar "Unit Rows":** The raw solar CSVs contain a secondary header unit row `[Wh]` which requires specific filtering (Solved in `import_solar_detailed.py`).
* **Timezones:** Raw HA data is UTC; Raw Solar is Local Time. Scripts now standardize this.
* **VAT on Savings:** Currently missing from the calculation (conservative estimate). Future update can add `* 1.25` to Spot Price.
* **Forecast Accuracy:** Break-even date assumes future performance matches the historical average.
* **Sensor Lag:** Minor timing differences handled via `.clip(lower=0)`.

## 6b. Found deviations


**Next Steps:**
1. Analyse the code and pinpoint everything that is very specific (dates, formats and so on)
2. Try to make everything as generic as possible to make it usable for others.
3. Document formatting of all input files nad make a user guide

## 7. AI Special Instructions
* Always propose the logic and get agreement before writing code.
* Always include proper comments to program syntax so that it's possible to understand what the functions does and how it does it.
* "When asked to 'sum up' or 'update the SDP', ALWAYS output the full, raw Markdown content of the entire SDP.md file. Do not summarize, abbreviate, or just list changes. Strictly preserve the existing headers, checkboxes, and formatting style."
* Never call solutions "Final", they are probably not