import pandas as pd
import matplotlib.pyplot as plt
import numpy as np

# --- CONFIGURATION ---
SOLAR_SYSTEM_COST_SEK = 143000
MAIN_FUSE = 25
VOLTAGE = 230
NUMBER_OF_PHASES = 3
CONTINUOUS_LOAD_FACTOR = 0.80  # Consumption during a full hour will be limited to this value

# Import data files
HOURLY_GRID_FILE = 'hourly_energy_data.csv'
SOLAR_DETAILED_FILE = 'solar_production_detailed.csv'
SPOT_PRICE_FILE = 'energy_prices_hourly.csv'
EXCHANGE_RATE_FILE = 'eur_sek_daily.csv'
MONTHLY_DATA_FILE = 'energy_data.csv'

# Output data files
MASTER_DATA_FILE = 'master_data.csv'

# Set display options for cleaner output
pd.set_option('display.max_columns', None)   # Show all columns
pd.set_option('display.width', 1000)         # Prevent wrapping to next line
pd.options.display.float_format = '{:,.2f}'.format

def load_master_hourly_data():
    """
    Ingests high-resolution sources (2023+) and merges them into a Master Dataframe.
    Includes "SMART ROBIN HOOD" (Profile-Based Redistribution) and
    "HISTORICAL INVOICE INJECTION" to reconstruct missing eras (2022).
    """
    print("--- 🔄 Building Master Hourly Timeline ---")

    try:
        df_grid = pd.read_csv(HOURLY_GRID_FILE)
        df_solar = pd.read_csv(SOLAR_DETAILED_FILE)
        df_prices = pd.read_csv(SPOT_PRICE_FILE)
        df_rates = pd.read_csv(EXCHANGE_RATE_FILE)
        df_monthly = pd.read_csv(MONTHLY_DATA_FILE)
    except FileNotFoundError as e:
        print(f"❌ Error: Missing data file: {e}")
        return None

    # 1. Convert Timestamps
    df_grid['Timestamp'] = pd.to_datetime(df_grid['Timestamp'])
    df_solar['Timestamp'] = pd.to_datetime(df_solar['Timestamp'])
    df_prices['Timestamp'] = pd.to_datetime(df_prices['Timestamp'])
    df_rates['Date'] = pd.to_datetime(df_rates['Date'])

    # 2. RESAMPLE SOLAR & TIMEZONE FIX
    df_solar['Timestamp'] = df_solar['Timestamp'] - pd.Timedelta(hours=1)
    df_solar['Timestamp'] = df_solar['Timestamp'].dt.tz_localize('UTC').dt.tz_convert('Europe/Stockholm')
    df_solar['Timestamp'] = df_solar['Timestamp'].dt.tz_localize(None)

    df_solar_h = df_solar.set_index('Timestamp').resample('h', label='left').sum().reset_index()

    # 3. MERGE (OUTER JOIN to keep Solar even if Grid is missing)
    master = pd.merge(df_grid, df_solar_h, on='Timestamp', how='outer')
    master = pd.merge(master, df_prices, on='Timestamp', how='left')

    master['Date'] = master['Timestamp'].dt.normalize()
    master = pd.merge(master, df_rates, on='Date', how='left')

    # Sort chronological and reset index
    master = master.sort_values('Timestamp').reset_index(drop=True)

    master['year'] = master['Timestamp'].dt.year
    master['month'] = master['Timestamp'].dt.month

    # --- 🏹 PHASE 3a: THE "SMART ROBIN HOOD" REDISTRIBUTOR (Micro-spikes) ---
    FUSE_LIMIT_KWH = (NUMBER_OF_PHASES * VOLTAGE * MAIN_FUSE) / 1000 * CONTINUOUS_LOAD_FACTOR
    columns_to_fix = ['imported_kwh', 'exported_kwh']

    for col in columns_to_fix:
        spike_indices = master[master[col] > FUSE_LIMIT_KWH].index.tolist()

        if spike_indices:
            print(f"   🏹 Detected {len(spike_indices)} catch-up spikes in '{col}'. Smart Redistributing...")
            for spike_idx in spike_indices:
                spike_val = master.at[spike_idx, col]

                # Look backwards for gaps
                gap_count = 0
                scan_idx = spike_idx - 1
                while scan_idx >= 0 and (pd.isna(master.at[scan_idx, col]) or master.at[scan_idx, col] == 0):
                    gap_count += 1
                    scan_idx -= 1

                if gap_count > 0:
                    start_idx = spike_idx - gap_count
                    window_indices = range(start_idx, spike_idx + 1)
                    solar_profile = master.loc[window_indices, 'production_kwh'].fillna(0)

                    if col == 'exported_kwh':
                        weights = solar_profile
                    else:
                        max_solar = solar_profile.max()
                        weights = pd.Series(1, index=window_indices) if max_solar == 0 else (
                                                                                                        max_solar * 1.1) - solar_profile

                    total_weight = weights.sum()
                    if total_weight > 0:
                        master.loc[window_indices, col] = spike_val * (weights / total_weight)
                    else:
                        master.loc[window_indices, col] = spike_val / (gap_count + 1)

    # --- 🚑 PHASE 3b: HISTORICAL INVOICE INJECTION & SMART GAP PATCHING ---
    # Replaces missing Grid Data (like 2022) using Official Invoice totals and Solar Profiles.

    missing_grid_mask = master['imported_kwh'].isna()

    if missing_grid_mask.any():
        print(f"   ⚠️ Patching {missing_grid_mask.sum()} hours of missing Grid Data using Invoice Totals...")

        # Get unique year/month combos that have missing data
        missing_periods = master[missing_grid_mask][['year', 'month']].drop_duplicates()

        for _, row in missing_periods.iterrows():
            y, m = int(row['year']), int(row['month'])

            # Find all missing hours for this specific month
            month_mask = (master['year'] == y) & (master['month'] == m)
            missing_month_mask = month_mask & missing_grid_mask
            missing_indices = master[missing_month_mask].index

            # Look up the official invoice totals for this month
            invoice_row = df_monthly[(df_monthly['year'] == y) & (df_monthly['month'] == m)]

            if invoice_row.empty:
                continue  # Skip if no invoice data exists for this era

            total_import_needed = invoice_row['imported_kwh'].values[0]
            total_export_needed = invoice_row['exported_kwh'].values[0]

            # Calculate how much grid data we ALREADY have for this month
            valid_month_mask = month_mask & ~missing_grid_mask
            already_imported = master.loc[valid_month_mask, 'imported_kwh'].sum()
            already_exported = master.loc[valid_month_mask, 'exported_kwh'].sum()

            # The remainder is what we need to distribute across the missing hours
            import_to_distribute = max(0, total_import_needed - already_imported)
            export_to_distribute = max(0, total_export_needed - already_exported)

            # Get the Solar Profile for ONLY the missing hours
            solar_profile = master.loc[missing_indices, 'production_kwh'].fillna(0)
            max_solar = solar_profile.max()

            # --- CALCULATE & APPLY WEIGHTS ---
            # EXPORT: Follows the sun
            if max_solar > 0 and export_to_distribute > 0:
                export_weights = solar_profile
                master.loc[missing_indices, 'exported_kwh'] = export_to_distribute * (
                            export_weights / export_weights.sum())
            else:
                master.loc[missing_indices, 'exported_kwh'] = export_to_distribute / len(missing_indices)

            # IMPORT: Inverse to the sun (more import when dark)
            if max_solar > 0 and import_to_distribute > 0:
                import_weights = (max_solar * 1.1) - solar_profile
                master.loc[missing_indices, 'imported_kwh'] = import_to_distribute * (
                            import_weights / import_weights.sum())
            else:
                master.loc[missing_indices, 'imported_kwh'] = import_to_distribute / len(missing_indices)

    # Fill any remaining NaNs (e.g., complete dead zones) with 0
    master['imported_kwh'] = master['imported_kwh'].fillna(0)
    master['exported_kwh'] = master['exported_kwh'].fillna(0)
    master['production_kwh'] = master['production_kwh'].fillna(0)

    # ---------------------------------------

    # 4. DYNAMIC RATES
    rates = df_monthly[['year', 'month', 'transfer_fee_rate_ore', 'tax_rate_ore', 'grid_gain_rate_ore']]
    master = pd.merge(master, rates, on=['year', 'month'], how='left')

    # 5. FINANCIAL CALCULATIONS
    master['spot_ore_kwh'] = master['spotprice_EUR_kWh'] * master['eur_sek_rate'] * 100

    calc_import = master['imported_kwh']
    calc_export = master['exported_kwh']

    master['self_consumed_kwh'] = (master['production_kwh'] - calc_export).clip(lower=0)
    master['household_usage_kwh'] = calc_import + master['self_consumed_kwh']

    # Financial Flows
    master['hourly_savings_ore'] = master['self_consumed_kwh'] * (
            master['spot_ore_kwh'] + master['transfer_fee_rate_ore'] + master['tax_rate_ore']
    )
    master['hourly_export_income_ore'] = calc_export * (
            master['spot_ore_kwh'] + master['grid_gain_rate_ore']
    )

    # Tax Reduction (Ends 2025)
    master['tax_reduction_benefit_sek'] = np.where(master['year'] <= 2025, calc_export * 0.60, 0.0)

    # Totals (SEK)
    master['hourly_savings_sek'] = master['hourly_savings_ore'] / 100
    master['hourly_export_income_sek'] = master['hourly_export_income_ore'] / 100
    master['hourly_import_cost_sek'] = (calc_import * (
            master['spot_ore_kwh'] + master['transfer_fee_rate_ore'] + master['tax_rate_ore'])) / 100

    master['total_benefit_sek'] = (
            master['hourly_savings_sek'] +
            master['hourly_export_income_sek'] +
            master['tax_reduction_benefit_sek']
    )

    # 6. SAVE TO CSV
    output_cols = [
        'Timestamp', 'imported_kwh', 'exported_kwh', 'production_kwh',
        'self_consumed_kwh', 'household_usage_kwh', 'spot_ore_kwh',
        'hourly_import_cost_sek', 'hourly_savings_sek', 'hourly_export_income_sek',
        'tax_reduction_benefit_sek', 'total_benefit_sek'
    ]

    master_save = master[output_cols].copy().round(4)
    master_save.to_csv(MASTER_DATA_FILE, index=False)

    print(f"💾 Master Data saved to: {MASTER_DATA_FILE}")
    print(f"✅ Master Hourly Engine Online: {len(master)} hours processed.")
    return master

def print_hybrid_payback_report(hourly_df, monthly_df):
    """
    Combines precise Hourly Data (2023+) with estimated Monthly Data (2021-2022)
    to create a complete historical Payback Report.
    """
    print("\n--- 💰 HYBRID FINANCIAL PERFORMANCE REPORT ---")

    # --- PART A: Process Hourly Data (FORCE 2023+) ---
    # FIX: We explicitly ignore any pre-2023 sensor data because it is incomplete.
    hourly_df_clean = hourly_df[hourly_df['year'] >= 2023].copy()

    hourly_stats = hourly_df_clean.groupby('year').agg({
        'production_kwh': 'sum',
        'self_consumed_kwh': 'sum',
        'exported_kwh': 'sum',
        'tax_reduction_benefit_sek': 'sum',
        'total_benefit_sek': 'sum'
    }).reset_index()

    # --- PART B: Process Monthly Data (Everything before 2023) ---
    # We use the monthly file for everything strictly BEFORE 2023
    monthly_historical = monthly_df[monthly_df['year'] < 2023].copy()

    # Filter out years with 0 production (before you bought the solar panels)
    monthly_historical = monthly_historical[monthly_historical['energy_production_kwh'] > 0].copy()

    if not monthly_historical.empty:
        # 1. Calculate Self Consumption (Production - Export)
        # Note: We must use 'energy_production_kwh' from the invoice CSV, not 'production_kwh'
        monthly_historical['self_consumed_kwh'] = (
                    monthly_historical['energy_production_kwh'] - monthly_historical['exported_kwh']).clip(lower=0)

        # 2. Calculate Savings (The Top-Down Formula)
        # Value = Self_Consumed * (Avg_Spot + Transfer + Tax)
        # We divide by 100 to convert Öre to SEK
        monthly_historical['savings_sek'] = monthly_historical['self_consumed_kwh'] * (
                monthly_historical['spot_price_import_ore'] +
                monthly_historical['transfer_fee_rate_ore'] +
                monthly_historical['tax_rate_ore']
        ) / 100

        # 3. Calculate Tax Benefit (60-öre)
        monthly_historical['tax_reduction_benefit_sek'] = monthly_historical['exported_kwh'] * 0.60

        # 4. Total Benefit
        # Income comes directly from Invoice Total (includes spot price export)
        monthly_historical['total_benefit_sek'] = (
                monthly_historical['savings_sek'] +
                monthly_historical['invoice_export_total_sek'] +
                monthly_historical['tax_reduction_benefit_sek']
        )

        # Group by Year
        monthly_stats = monthly_historical.groupby('year').agg({
            'energy_production_kwh': 'sum',
            'self_consumed_kwh': 'sum',
            'exported_kwh': 'sum',
            'tax_reduction_benefit_sek': 'sum',
            'total_benefit_sek': 'sum'
        }).reset_index().rename(columns={'energy_production_kwh': 'production_kwh'})

        # Combine the two datasets
        final_summary = pd.concat([monthly_stats, hourly_stats], ignore_index=True)
    else:
        final_summary = hourly_stats

    # --- PART C: Final Calculation ---
    final_summary = final_summary.sort_values('year').set_index('year')

    final_summary = final_summary.rename(columns={
        'production_kwh': 'Prod (kWh)',
        'self_consumed_kwh': 'Self (kWh)',
        'exported_kwh': 'Sold (kWh)',
        'tax_reduction_benefit_sek': '60-öre (SEK)',
        'total_benefit_sek': 'Total Benefit (SEK)'
    })

    # ROI Math
    final_summary['Cumulative (SEK)'] = final_summary['Total Benefit (SEK)'].cumsum()
    final_summary['ROI (%)'] = (final_summary['Cumulative (SEK)'] / SOLAR_SYSTEM_COST_SEK) * 100

    print(final_summary)

    # Payback Prediction
    total_earned = final_summary['Total Benefit (SEK)'].sum()
    remaining = SOLAR_SYSTEM_COST_SEK - total_earned

    print("-" * 80)
    print(f"📉 Initial Investment:   {SOLAR_SYSTEM_COST_SEK:,.0f} SEK")
    print(f"💵 Total Earned Back:    {total_earned:,.0f} SEK")
    print(f"⏳ Remaining to Payoff:  {remaining:,.0f} SEK")

    if remaining > 0:
        # Use recent daily average for prediction
        days_in_dataset = (hourly_df['Timestamp'].max() - hourly_df['Timestamp'].min()).days
        # Use total earned average for better long-term prediction
        daily_avg = total_earned / days_in_dataset if days_in_dataset > 0 else 0

        if daily_avg > 0:
            days_left = remaining / daily_avg
            estimated_date = hourly_df['Timestamp'].max() + pd.Timedelta(days=days_left)
            print(f"📅 Estimated Break-Even: {estimated_date.strftime('%Y-%B-%d')} ({days_left / 365:.1f} years)")
        else:
            print("⚠️ Data insufficient to predict break-even.")
    else:
        print("🎉 CONGRATULATIONS! Your system is fully paid off!")

def plot_diagnostic_audit(df, date_to_inspect):
    """
    Plots a high-precision 24-hour view of a specific day.
    """
    print(f"\n--- 📊 GENERATING DIAGNOSTIC PLOT FOR {date_to_inspect} ---")

    target_date = pd.to_datetime(date_to_inspect).date()
    day_data = df[df['Timestamp'].dt.date == target_date].copy()

    if day_data.empty:
        print(f"❌ No data found for {date_to_inspect}")
        return

    sns.set_theme(style="whitegrid")
    plt.figure(figsize=(14, 7))

    ax1 = plt.gca()
    ax1.fill_between(day_data['Timestamp'], day_data['production_kwh'], color='#f39c12', alpha=0.4,
                     label='Solar Production (kWh)')
    ax1.plot(day_data['Timestamp'], day_data['exported_kwh'], color='#27ae60', linewidth=2.5,
             label='Exported to Grid (kWh)')
    ax1.plot(day_data['Timestamp'], day_data['household_usage_kwh'], color='#2980b9', linewidth=2, linestyle='--',
             label='House Usage (kWh)')

    ax2 = ax1.twinx()
    ax2.plot(day_data['Timestamp'], day_data['spot_ore_kwh'], color='#c0392b', linewidth=1.5, linestyle=':', alpha=0.8,
             label='Spot Price (Öre)')

    ax1.set_ylabel("Energy (kWh)", fontweight='bold')
    ax2.set_ylabel("Spot Price (Öre/kWh)", color='#c0392b', fontweight='bold')
    ax2.grid(False)

    ax1.xaxis.set_major_locator(mdates.HourLocator(interval=2))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
    ax1.set_xlabel("Hour of Day", fontweight='bold')

    plt.title(f"Diagnostic Audit: {date_to_inspect} (Solar Alignment Check)", fontsize=14, fontweight='bold')

    lines_1, labels_1 = ax1.get_legend_handles_labels()
    lines_2, labels_2 = ax2.get_legend_handles_labels()
    ax1.legend(lines_1 + lines_2, labels_1 + labels_2, loc='upper left', frameon=True)

    plt.tight_layout()
    plt.show()

def check_reconciliation(hourly_df, monthly_df):
    """
    Compares summed hourly data (Volume AND Cost) against official invoices.
    """
    print("\n--- 💰 FINANCIAL RECONCILIATION REPORT ---")

    # 1. Aggregate Hourly Data
    hourly_sums = hourly_df.groupby(['year', 'month']).agg({
        'imported_kwh': 'sum',
        'exported_kwh': 'sum',
        'hourly_import_cost_sek': 'sum',
        'hourly_export_income_sek': 'sum'
    }).reset_index()

    # 2. Merge with Official Data (including Fixed Fees)
    merged = pd.merge(
        hourly_sums,
        monthly_df[[
            'year', 'month',
            'imported_kwh', 'invoice_import_total_sek',
            'exported_kwh', 'invoice_export_total_sek',
            'network_fee_monthly_sek', 'power_contract_monthly_sek'
        ]],
        on=['year', 'month'],
        suffixes=('_calc', '_real')
    )

    # 3. Adjust Calculated Cost to include Fixed Fees (Apples-to-Apples)
    # Formula: Sum(Hourly Variable Cost) + Fixed Network Fee + Fixed Contract Fee
    merged['calc_total_import_cost'] = (
            merged['hourly_import_cost_sek'] +
            merged['network_fee_monthly_sek'].fillna(0) +
            merged['power_contract_monthly_sek'].fillna(0)
    )

    # 4. Calculate Differences
    merged['diff_cost_sek'] = merged['calc_total_import_cost'] - merged['invoice_import_total_sek']
    merged['diff_income_sek'] = merged['hourly_export_income_sek'] - merged['invoice_export_total_sek']

    # 5. Calculate Cost Error %
    merged['cost_error_%'] = 0.0
    mask = merged['invoice_import_total_sek'] > 0
    merged.loc[mask, 'cost_error_%'] = (merged.loc[mask, 'diff_cost_sek'] / merged.loc[
        mask, 'invoice_import_total_sek']) * 100

    # Print the Report
    cols = [
        'year', 'month',
        'invoice_import_total_sek', 'calc_total_import_cost', 'diff_cost_sek', 'cost_error_%',
        'invoice_export_total_sek', 'hourly_export_income_sek', 'diff_income_sek'
    ]

    print(merged[cols])

    avg_err = merged['cost_error_%'].mean()
    print(f"\n💡 Average Cost Difference: {avg_err:.2f}%")

    if -21 < avg_err < -19:
        print("🕵️ DIAGNOSIS: The difference is consistent with VAT (Moms).")
        print("   Your invoices likely include 25% VAT, but our Spot Prices do not.")
    elif abs(avg_err) < 5:
        print("✅ SUCCESS: Calculated costs match invoices tightly!")
    else:
        print("⚠️ WARNING: Significant cost deviation. Check if Fixed Fees are missing or tax rates are wrong.")


import seaborn as sns
import matplotlib.dates as mdates


def plot_diagnostic_audit(df, date_to_inspect):
    """
    Plots a high-precision 24-hour view of a specific day.
    Goal: Verify that Solar Peak aligns with 'Solar Noon' (approx 13:00 Summer / 12:00 Winter in Sweden)
    and that Export never starts before Production.
    """
    print(f"\n--- 📊 GENERATING DIAGNOSTIC PLOT FOR {date_to_inspect} ---")

    # 1. Filter for the specific day
    target_date = pd.to_datetime(date_to_inspect).date()
    day_data = df[df['Timestamp'].dt.date == target_date].copy()

    if day_data.empty:
        print(f"❌ No data found for {date_to_inspect}")
        return

    # 2. Setup the "Super-Nice" Style
    sns.set_theme(style="whitegrid")
    plt.figure(figsize=(14, 7))

    # 3. Primary Axis: Energy (kWh)
    ax1 = plt.gca()

    # Area Chart for Solar Production (Soft Orange)
    ax1.fill_between(day_data['Timestamp'], day_data['production_kwh'],
                     color='#f39c12', alpha=0.4, label='Solar Production (kWh)')

    # Line Chart for Export (Green)
    ax1.plot(day_data['Timestamp'], day_data['exported_kwh'],
             color='#27ae60', linewidth=2.5, label='Exported to Grid (kWh)')

    # Line Chart for Household Usage (Blue)
    ax1.plot(day_data['Timestamp'], day_data['household_usage_kwh'],
             color='#2980b9', linewidth=2, linestyle='--', label='House Usage (kWh)')

    # 4. Secondary Axis: Price (Öre)
    ax2 = ax1.twinx()
    ax2.plot(day_data['Timestamp'], day_data['spot_ore_kwh'],
             color='#c0392b', linewidth=1.5, linestyle=':', alpha=0.8, label='Spot Price (Öre)')

    # 5. Formatting
    ax1.set_ylabel("Energy (kWh)", fontweight='bold')
    ax2.set_ylabel("Spot Price (Öre/kWh)", color='#c0392b', fontweight='bold')
    ax2.grid(False)  # Turn off grid for price to avoid clutter

    # Time formatting on X-Axis
    ax1.xaxis.set_major_locator(mdates.HourLocator(interval=2))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
    ax1.set_xlabel("Hour of Day", fontweight='bold')

    plt.title(f"Diagnostic Audit: {date_to_inspect} (Solar Alignment Check)", fontsize=14, fontweight='bold')

    # Combine Legends
    lines_1, labels_1 = ax1.get_legend_handles_labels()
    lines_2, labels_2 = ax2.get_legend_handles_labels()
    ax1.legend(lines_1 + lines_2, labels_1 + labels_2, loc='upper left', frameon=True)

    plt.tight_layout()
    plt.show()

if __name__ == "__main__":
    print("--- Solar & Electric Stats Program ---")

    # Load the high-res engine
    hourly_data = load_master_hourly_data()
    monthly_data = pd.read_csv(MONTHLY_DATA_FILE)  # Load this early now

    if hourly_data is not None:

        try:
            # Run Hybrid Report
            print_hybrid_payback_report(hourly_data, monthly_data)
            # Run the Reconciliation Check
            # check_reconciliation(hourly_data, monthly_data)

            # RUN THE VISUAL CHECK
            # Pick a sunny summer day where you know you exported energy
            #plot_diagnostic_audit(hourly_data, '2024-07-21')

        except FileNotFoundError:
            print(f"⚠️ Could not load {MONTHLY_DATA_FILE}, skipping reconciliation check.")

        # 4. Print the Financial Report
        # print_payback_report(hourly_data)