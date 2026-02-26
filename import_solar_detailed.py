import pandas as pd
import glob
import os

# CONFIGURATION
# Look for any file matching this pattern
INPUT_PATTERN = 'Solar_Energy_*.csv'
OUTPUT_FILE = 'solar_production_detailed.csv'


def run_solar_import():
    print(f"--- ☀️ Starting Detailed Solar Import ---")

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

    # Rename columns first
    master_df = master_df.rename(columns={
        'Datum och tid': 'Timestamp',
        'Solelsproduktion': 'production_wh'
    })

    # --- 3.1 FILTER METADATA ROWS (The Fix) ---
    # We remove rows where the Timestamp is just the text format description
    master_df = master_df[master_df['Timestamp'] != '[dd.MM.yyyy HH:mm]']

    # 3.2 Parse Date (dd.MM.yyyy HH:mm)
    master_df['Timestamp'] = pd.to_datetime(master_df['Timestamp'], format='%d.%m.%Y %H:%M')

    # 3.3 Convert Wh to kWh
    # Ensure the column is numeric (strings like '[Wh]' might have made it an object column)
    master_df['production_wh'] = pd.to_numeric(master_df['production_wh'])
    master_df['production_kwh'] = master_df['production_wh'] / 1000.0

    # 4. FINAL CLEANUP
    master_df = master_df.sort_values('Timestamp')

    # Only round the numeric column. This is instant.
    master_df['production_kwh'] = master_df['production_kwh'].round(4)

    # Drop the old 'wh' column and keep the clean 'kwh'
    final_df = master_df[['Timestamp', 'production_kwh']]

    # Fill NaN with 0
    final_df = final_df.fillna(0)

    # 5. SAVE
    final_df.to_csv(OUTPUT_FILE, index=False)

    print(f"✅ Success! Merged {len(all_files)} years of data.")
    print(f"   Total Rows: {len(final_df)}")
    print(f"   Saved to: {OUTPUT_FILE}")
    print("\nPreview:")
    print(final_df.head())


if __name__ == "__main__":
    run_solar_import()