import pandas as pd
import glob
import os

# CONFIGURATION
# Look for any file matching this pattern
INPUT_PATTERN = 'GUI_ENERGY_PRICES_*.csv'
OUTPUT_FILE = 'energy_prices_hourly.csv'

def run_energy_prices_import():
    print(f"--- ☀️ Starting Energy Prices Import ---")

    # 1. FIND FILES
    all_files = glob.glob(INPUT_PATTERN)

    if not all_files:
        print(f"❌ No files found matching '{INPUT_PATTERN}'")
        return

    print(f"Found {len(all_files)} files: {[os.path.basename(f) for f in all_files]}")

    master_df = pd.DataFrame()

    # 2. LOOP AND LOAD
    for filename in all_files:
        print(f"   Reading: {filename}...")
        try:
            # Load CSV, treating 'n/a' as empty
            df = pd.read_csv(filename, na_values=['n/a'])

            # Append to the master list
            master_df = pd.concat([master_df, df], ignore_index=True)

        except Exception as e:
            print(f"   ⚠️ Error reading {filename}: {e}")


    # 3. CLEANING & FORMATTING
    if master_df.empty:
        print("❌ Error: No data loaded.")
        return

    print("   Processing data...")

    # Split "01/01/2018 00:00:00 - 01/01/2018 01:00:00" into two parts
    # We take [0] which is the start of the hour.
    master_df['Timestamp'] = master_df['MTU (CET/CEST)'].str.split(' - ').str[0]

    # Parse Date (dd/MM/yyyy HH:mm)
    master_df['Timestamp'] = pd.to_datetime(
        master_df['Timestamp'],
        format='%d/%m/%Y %H:%M:%S',
        errors='coerce'
    )

    # Remove the rows that failed to parse (the footers/headers)
    master_df = master_df.dropna(subset=['Timestamp'])

    # CONVERT EUR/MWh TO EUR/kWh
    # Using .get() or specific name to ensure we catch the right column
    price_col = 'Day-ahead Price (EUR/MWh)'
    master_df['spotprice_EUR_kWh'] = pd.to_numeric(master_df[price_col], errors='coerce') / 1000.0

    # FINAL CLEANUP
    master_df = master_df.sort_values('Timestamp')

    # We keep only the useful columns
    final_df = master_df[['Timestamp', 'spotprice_EUR_kWh']].copy()

    # Round to 6 decimals (prices per kWh are small in EUR)
    final_df['spotprice_EUR_kWh'] = final_df['spotprice_EUR_kWh'].round(6)

    # SAVE
    final_df.to_csv(OUTPUT_FILE, index=False)

    print(f"✅ Success! Processed {len(all_files)} rows.")
    print(f"   Total Rows: {len(final_df)}")
    print(f"   Saved to: {OUTPUT_FILE}")
    print("\nPreview (First 5 rows):")
    print(final_df.head())

if __name__ == "__main__":
    run_energy_prices_import()