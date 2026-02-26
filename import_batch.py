import pandas as pd
import numpy as np
import re
import os

INPUT_FILE = 'google_sheet_dump.csv'
PRODUCTION_FILE = 'energy_production_month.csv'
OUTPUT_FILE = 'energy_data.csv'

# 🧹 SWEDISH NUMBER SANITIZER
# Converts localized text strings into calculable floats.
# 1. Strips 'thousands separator' spaces (including non-breaking \xa0).
# 2. Converts decimal commas (,) to dots (.).
# 3. Normalizes typographical minus signs (−) to standard hyphens (-).
# 4. Optional 'allow_negative':
#    - If False (default): Returns the absolute value (treats costs as positive).
#    - If True: Keeps the negative sign (used for subsidies/credits).

def parse_swedish_number(text_value, allow_negative=False):
    if not isinstance(text_value, str):
        return 0.0
    clean = text_value.replace("\xa0", "").replace(" ", "").replace(",", ".").replace("−", "-").strip(".")
    try:
        val = float(clean)
        return val if allow_negative else abs(val)
    except ValueError:
        return 0.0


# 🔍 DATA EXTRACTION HELPER
# This function searches the invoice text for a specific label (pattern).
# It uses 'Capture Groups' (the parentheses in the regex) to isolate the
# numerical value from the surrounding text.
#
# Example: If pattern is 'Tax: ([\d,]+) kr', it grabs just the digits.
# It then cleans the string (removes spaces/commas) via parse_swedish_number.
# Returns 0.0 if the pattern is not found to prevent the script from crashing.

def extract_value(pattern, text):
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        return parse_swedish_number(match.group(1))
    return 0.0

# 🏷️ UNIT RATE EXTRACTION HELPER
# Specifically targets prices following the 'à' symbol (e.g., "Snittpris ... à 85,20 öre").
# 1. full_pattern: Combines the label with a regex to find the 'à' and the following number.
# 2. Handles Units: Automatically detects if the price is in 'kr' or 'öre'.
# 3. Normalization: If the unit is 'kr', it converts the value to 'öre' (* 100)
#    to ensure all rates in the final CSV use a consistent scale.
# 4. Flexibility: Supports both standard hyphens and Swedish typographical minus signs.

def extract_rate_flexible(pattern_start, text):
    """Finds rate. Matches '... à -XX öre' allowing both hyphen types."""
    full_pattern = pattern_start + r".*?à\s*([-−]?[\d\s,]+)\s*(öre|kr)"
    match = re.search(full_pattern, text, re.IGNORECASE)
    if match:
        val = parse_swedish_number(match.group(1))
        unit = match.group(2).lower()
        if 'kr' in unit:
            return val * 100
        return val
    return 0.0


def run_batch_import():
    print(f"--- 🚀 Batch Import (Invoices + Production) ---")
    print(f"Looking for invoice file: {os.path.abspath(INPUT_FILE)}")

    # --- STEP 1: LOAD INVOICE DATA ---
    try:
        df = pd.read_csv(INPUT_FILE, header=None, dtype=str, encoding='utf-8-sig').fillna("")
        print(f"✅ Invoice file loaded. Shape: {df.shape}")

    except FileNotFoundError:
        print(f"❌ Error: Could not find {INPUT_FILE}")
        return

    processed_rows = []

    for col_idx in df.columns:
        try:
            raw_year = str(df.iloc[0, col_idx]).strip()
            raw_month = str(df.iloc[1, col_idx]).strip()
            if not raw_year.isdigit() or not raw_month.isdigit(): continue
            year = int(raw_year)
            month = int(raw_month)
        except:
            continue

        col_data = df.iloc[2:, col_idx].tolist()
        full_text = " ".join(col_data)
        if len(full_text) < 20: continue

        # --- IMPORT SECTION (Your Approved Logic) ---
        imported_kwh = extract_value(r"Elöverföring,\s*([\d\s]+)\s*kWh", full_text)
        network_fee = extract_value(r"Elnätsabonnemang.*?\s([\d\s,]+)\s*kr", full_text)

        contract_fee_annual = extract_value(r"Elavtal årsavgift.*?([\d\s,]+)\s*kr", full_text)
        if contract_fee_annual > 0:
            contract_fee = contract_fee_annual / 12
        else:
            contract_fee = extract_value(r"Elavtal.*?månadsavgift.*?([\d\s,]+)\s*kr", full_text)

        transfer_rate = extract_rate_flexible(r"Elöverföring", full_text)
        tax_rate = extract_rate_flexible(r"Energiskatt", full_text)

        # Spot Price Import
        spot_import_ore = 0.0
        # Priority 1: Ditt snittpris (2024+)
        match_new_avg = re.search(r"Ditt snittpris\s*([\d\s,]+)\s*(öre|kr)", full_text, re.IGNORECASE)
        if match_new_avg:
            val = parse_swedish_number(match_new_avg.group(1))
            unit = match_new_avg.group(2).lower()
            spot_import_ore = val * 100 if 'kr' in unit else val
        # Priority 2: Snittpris
        if spot_import_ore == 0:
            spot_import_ore = extract_rate_flexible(r"Snittpris", full_text)
        # Priority 3: Positive Spotpris
        if spot_import_ore == 0:
            match_pos_spot = re.search(r"Spotpris.*?à\s*([\d\s,]+)\s*(öre|kr)", full_text, re.IGNORECASE)
            if match_pos_spot:
                val = parse_swedish_number(match_pos_spot.group(1))
                unit = match_pos_spot.group(2).lower()
                spot_import_ore = val * 100 if 'kr' in unit else val
        # Priority 4: El, rörligt pris
        if spot_import_ore == 0:
            spot_import_ore = extract_rate_flexible(r"El, rörligt pris", full_text)

        # Real Cost
        grid_total = extract_value(r"Totalt E.ON Energidistribution.*?\s([\d\s,]+)\s*kr", full_text)
        trade_total = extract_value(r"Totalt E.ON Energilösningar.*?\s([\d\s,]+)\s*kr", full_text)
        invoice_import_total = round(grid_total + trade_total, 2)

        # Elstöd
        elstod_matches = re.findall(r"statlig elpriskompensation.*?([-−]?[\d\s,]+)\s*kr", full_text, re.IGNORECASE)
        govt_compensation = 0.0
        for match in elstod_matches:
            govt_compensation += parse_swedish_number(match, allow_negative=True)
        govt_compensation = round(abs(govt_compensation), 2)

        # --- EXPORT SECTION ---
        exported_kwh = extract_value(r"Nätnytta,\s*([\d\s]+)\s*kWh", full_text)
        if exported_kwh == 0:
            exported_kwh = extract_value(r"Förlustersättning,\s*([\d\s]+)\s*kWh", full_text)

        grid_gain_rate = extract_rate_flexible(r"Nätnytta", full_text)
        if grid_gain_rate == 0:
            grid_gain_rate = extract_rate_flexible(r"Förlustersättning", full_text)

        spot_export_ore = 0.0
        if exported_kwh > 0:
            # STRATEGY 1: Precision Volume Match
            kwh_int = int(exported_kwh)
            kwh_str = str(kwh_int)
            kwh_pattern = r"\s*".join(list(kwh_str))

            specific_regex = r"Spotpris,\s*" + kwh_pattern + r"\s*kWh.*?à\s*([-−]?[\d\s,]+)\s*(öre|kr)"
            match_spot = re.search(specific_regex, full_text, re.IGNORECASE)

            if match_spot:
                val = parse_swedish_number(match_spot.group(1))
                unit = match_spot.group(2).lower()
                spot_export_ore = val * 100 if 'kr' in unit else val
            else:
                # STRATEGY 2: Fallback for Mismatched Volumes
                fallback_regex = r"Spotpris.{1,50}à\s*([-−][\d\s,]+)\s*(öre|kr)"
                match_neg_spot = re.search(fallback_regex, full_text, re.IGNORECASE)
                if match_neg_spot:
                    val = parse_swedish_number(match_neg_spot.group(1))
                    unit = match_neg_spot.group(2).lower()
                    spot_export_ore = val * 100 if 'kr' in unit else val

        invoice_export_total = extract_value(r"Avdrag för sålt till E.ON\s*([-]?[\d\s,]+)\s*kr", full_text)
        if invoice_export_total == 0:
            tillgodo = extract_value(r"Tillgodo\s*([\d\s,]+)\s*kr", full_text)
            if tillgodo > 0:
                invoice_export_total = round(tillgodo + invoice_import_total, 2)
        else:
            invoice_export_total = round(invoice_export_total, 2)

        processed_rows.append({
            'year': year, 'month': month,
            'imported_kwh': imported_kwh,
            'network_fee_monthly_sek': network_fee,
            'transfer_fee_rate_ore': transfer_rate,
            'tax_rate_ore': tax_rate,
            'power_contract_monthly_sek': contract_fee,
            'spot_price_import_ore': spot_import_ore,
            'invoice_import_total_sek': invoice_import_total,
            'govt_compensation_sek': govt_compensation,
            'exported_kwh': exported_kwh,
            'grid_gain_rate_ore': grid_gain_rate,
            'spot_price_export_ore': spot_export_ore,
            'invoice_export_total_sek': invoice_export_total
        })

    if processed_rows:
        invoice_df = pd.DataFrame(processed_rows)

        # --- STEP 2: MERGE PRODUCTION DATA ---
        print(f"\n--- ☀️ Merging Production Data ---")
        if os.path.exists(PRODUCTION_FILE):
            try:
                # Read CSV, assume header exists.
                prod_df = pd.read_csv(PRODUCTION_FILE)

                # Clean up columns just in case
                prod_df.columns = [c.strip().lower() for c in prod_df.columns]

                # Convert 'energy_production_kwh' from Swedish format ("1 234,56") to float
                if 'energy_production_kwh' in prod_df.columns:
                    prod_df['energy_production_kwh'] = (
                        prod_df['energy_production_kwh']
                        .astype(str)
                        .str.replace(" ", "")
                        .str.replace(",", ".")
                        .str.replace("nan", "0")
                    )
                    prod_df['energy_production_kwh'] = pd.to_numeric(prod_df['energy_production_kwh'],
                                                                     errors='coerce').fillna(0)

                    # Merge on year/month
                    invoice_df = pd.merge(invoice_df, prod_df[['year', 'month', 'energy_production_kwh']],
                                          on=['year', 'month'], how='left')

                    # Fill missing production with 0 (e.g. older years)
                    invoice_df['energy_production_kwh'] = invoice_df['energy_production_kwh'].fillna(0)

                    print(f"✅ Production data merged successfully.")
                else:
                    print(f"⚠️ Warning: Column 'energy_production_kwh' not found in {PRODUCTION_FILE}")

            except Exception as e:
                print(f"⚠️ Warning: Could not process {PRODUCTION_FILE}. Error: {e}")
                # Create empty columns if merge fails
                invoice_df['energy_production_kwh'] = 0.0
                invoice_df['self_consumed_kwh'] = 0.0
                invoice_df['total_consumed_kwh'] = invoice_df['imported_kwh']
        else:
            print(f"ℹ️ Info: {PRODUCTION_FILE} not found. Skipping merge.")
            invoice_df['energy_production_kwh'] = 0.0
            invoice_df['self_consumed_kwh'] = 0.0
            invoice_df['total_consumed_kwh'] = invoice_df['imported_kwh']

        # Save Final File
        final_df = invoice_df.sort_values(['year', 'month'])
        final_df.to_csv(OUTPUT_FILE, index=False)
        print(f"\n🎉 Successfully saved {len(final_df)} months to {OUTPUT_FILE}!")

    else:
        print("\n❌ No rows were processed.")


if __name__ == "__main__":
    run_batch_import()