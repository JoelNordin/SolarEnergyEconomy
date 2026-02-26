import pandas as pd

# CONFIGURATION
INPUT_FILE_EXPORT = 'P1IP_Export_hourly.csv'
INPUT_FILE_IMPORT = 'P1IP_Import_hourly.csv'
OUTPUT_FILE = 'hourly_energy_data.csv'  # New Combined Output Name


def process_sensor_file(file_path, value_column_name):
    """
    Helper function that reads a raw Home Assistant CSV (Cumulative + UTC),
    converts it to Swedish Time, calculates the hourly delta,
    and returns a clean DataFrame with just Timestamp and the Value.
    """
    print(f"   Processing: {file_path}...")

    try:
        df = pd.read_csv(file_path)
    except FileNotFoundError:
        print(f"❌ Error: File {file_path} not found.")
        return None

    # 1. TIMEZONE CORRECTION
    # Convert 'Z' (UTC) to 'Europe/Stockholm' (+1/+2)
    df['last_changed'] = pd.to_datetime(df['last_changed'], utc=True)
    df['Timestamp'] = df['last_changed'].dt.tz_convert('Europe/Stockholm').dt.tz_localize(None)

    # 2. CALCULATE DELTA (Hourly Flow)
    # Convert cumulative 'odometer' readings to hourly consumption/production
    df[value_column_name] = df['state'].diff()

    # 3. CLEANING
    # Drop the first row (NaN)
    df = df.dropna(subset=[value_column_name])

    # Filter out negative values (sensor resets)
    df = df[df[value_column_name] >= 0]

    # Return only the columns we need for the merge
    return df[['Timestamp', value_column_name]]


def run_hourly_import():
    print(f"--- 🚀 Starting Combined Hourly Import ---")

    # Step 1: Process Export Data
    df_export = process_sensor_file(INPUT_FILE_EXPORT, 'exported_kwh')

    # Step 2: Process Import Data
    df_import = process_sensor_file(INPUT_FILE_IMPORT, 'imported_kwh')

    if df_export is None or df_import is None:
        print("❌ Critical Error: One or more input files are missing. Stopping.")
        return

    # Step 3: THE MERGE (Outer Join)
    # on='Timestamp': Match rows based on time.
    # how='outer': Keep ALL times. If Import exists but Export is missing, keep Import and fill Export with NaN.
    print(f"   Merging data...")
    final_df = pd.merge(df_import, df_export, on='Timestamp', how='outer')

    # Step 4: Handle Gaps (NaN)
    # If one sensor was offline, fill the missing value with 0 so math doesn't break.
    final_df = final_df.fillna(0)

    # Step 5: Formatting
    # Sort by time to ensure the CSV is chronological
    final_df = final_df.sort_values('Timestamp')

    # Round for clean output
    final_df['imported_kwh'] = final_df['imported_kwh'].round(3)
    final_df['exported_kwh'] = final_df['exported_kwh'].round(3)

    # Step 6: Save
    final_df.to_csv(OUTPUT_FILE, index=False)

    print(f"✅ Success! Saved {len(final_df)} rows to {OUTPUT_FILE}.")
    print("\n--- Preview of Combined Data ---")
    print(final_df.head())


if __name__ == "__main__":
    run_hourly_import()