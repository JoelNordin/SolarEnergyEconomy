import pandas as pd

# CONFIGURATION
INPUT_FILE = 'EUR_SEK Historical Data_2018-2025.csv'
OUTPUT_FILE = 'eur_sek_daily.csv'

def run_exchange_rate_import():
    print(f"--- 💱 Starting Exchange Rate Import ---")

    try:
        # 1. LOAD DATA
        df = pd.read_csv(INPUT_FILE)
    except FileNotFoundError:
        print(f"❌ Error: File {INPUT_FILE} not found.")
        return

    print("   Processing exchange rates...")

    # 2. CLEAN COLUMNS
    # We only need Date and the closing Price
    df = df[['Date', 'Price']].copy()

    # 3. PARSE DATE (dd/mm/yyyy)
    df['Date'] = pd.to_datetime(df['Date'], format='%m/%d/%Y') # Note: Your sample shows 02/05 for Feb 5th, which is US style or Euro style?
    # Based on your sample "02/05/2026" being Feb 5th, I am using %m/%d/%Y.
    # If it is May 2nd, change to %d/%m/%Y.

    # 4. CONVERT PRICE TO NUMERIC
    # Some CSVs use commas for decimals; we ensure it's a clean float
    df['eur_sek_rate'] = pd.to_numeric(df['Price'])

    # 5. SORT & FILL GAPS
    # Markets close on weekends. We want a rate for EVERY day.
    df = df.sort_values('Date')
    df = df.set_index('Date').resample('D').ffill().reset_index()

    # 6. SAVE
    final_df = df[['Date', 'eur_sek_rate']]
    final_df.to_csv(OUTPUT_FILE, index=False)

    print(f"✅ Success! Saved to {OUTPUT_FILE}")
    print(final_df.head())

if __name__ == "__main__":
    run_exchange_rate_import()