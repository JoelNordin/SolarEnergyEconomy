import re
import pandas as pd
import os

# CONFIGURATION
INPUT_FILE = 'invoice_text.txt'
CSV_FILE = 'energy_data.csv'


def parse_swedish_number(text_value):
    """
    Converts Swedish number strings (e.g., "2 771", "22,05") into Python floats.
    """
    if not text_value:
        return 0.0
    # Remove spaces (thousands separators)
    clean = text_value.replace(" ", "")
    # Replace comma with dot
    clean = clean.replace(",", ".")
    return float(clean)


def extract_value(pattern, text):
    """
    Finds a specific pattern in the text and returns the number found.
    """
    match = re.search(pattern, text)
    if match:
        return parse_swedish_number(match.group(1))
    return 0.0


def run_import():
    print("--- 🧾 E.ON Invoice Parser ---")

    # 1. Read the text file
    try:
        with open(INPUT_FILE, 'r', encoding='utf-8') as f:
            raw_text = f.read()
    except FileNotFoundError:
        print(f"❌ Error: Could not find {INPUT_FILE}")
        return

    # 2. Ask User for Date (Since date is hard to find in the messy text)
    input_year = input("Enter Year (e.g., 2023): ")
    input_month = input("Enter Month (1-12): ")

    # 3. EXTRACT DATA USING REGEX (The Magic Part)

    # --- IMPORT (CONSUMPTION) ---
    # Look for "Elöverföring", grab the number before "kWh"
    imported_kwh = extract_value(r"Elöverföring,\s*([\d\s]+)\s*kWh", raw_text)

    # Look for "Elnätsabonnemang", grab the price
    network_fee = extract_value(r"Elnätsabonnemang.*?\s([\d\s,]+)\s*kr", raw_text)

    # Look for "Elöverföring", grab the price before "öre"
    transfer_rate = extract_value(r"Elöverföring.*?à\s*([\d\s,]+)\s*öre", raw_text)

    # Look for "Energiskatt", grab the price before "öre"
    tax_rate = extract_value(r"Energiskatt.*?à\s*([\d\s,]+)\s*öre", raw_text)

    # Look for "Elavtal årsavgift", grab the price at the end of the line
    contract_fee = extract_value(r"Elavtal.*?([\d\s,]+)\s*kr$", raw_text)
    if contract_fee == 0:
        # Fallback: Sometimes it might be 'månadsavgift'
        contract_fee = extract_value(r"Elavtal.*?månadsavgift.*?([\d\s,]+)\s*kr", raw_text)

    # Spot Price Import (Often listed as kr/kWh, we need Öre)
    # Regex: Look for "El, rörligt pris", find value before "kr"
    spot_import_kr = extract_value(r"El, rörligt pris.*?à\s*([\d\s,]+)\s*kr", raw_text)
    spot_import_ore = spot_import_kr * 100

    # Invoice Total (Import)
    # Look for "Köpt från E.ON"
    invoice_import_total = extract_value(r"Köpt från E.ON\s*([\d\s,]+)\s*kr", raw_text)

    # --- EXPORT (PRODUCTION) ---
    # Look for "Förlustersättning" or "Spotpris", grab kWh
    exported_kwh = extract_value(r"Förlustersättning,\s*([\d\s]+)\s*kWh", raw_text)

    # Grid Gain (Förlustersättning). Often negative in text, we want positive rate.
    grid_gain_val = extract_value(r"Förlustersättning.*?à\s*([-]?[\d\s,]+)\s*öre", raw_text)
    grid_gain_rate = abs(grid_gain_val)  # Ensure positive

    # Spot Price Export. Often negative in text (kr), we want positive rate (Öre).
    spot_export_kr = extract_value(r"Spotpris.*?à\s*([-]?[\d\s,]+)\s*kr", raw_text)
    spot_export_ore = abs(spot_export_kr) * 100

    # Invoice Total (Export)
    # Look for "Avdrag för sålt till E.ON"
    invoice_export_total = extract_value(r"Avdrag för sålt till E.ON\s*([-]?[\d\s,]+)\s*kr", raw_text)
    invoice_export_total = abs(invoice_export_total)  # Store as positive value (Credit)

    # 4. PREVIEW DATA
    print("\n--- Data Found ---")
    print(f"Date: {input_year}-{input_month}")
    print(f"Import: {imported_kwh} kWh | Cost: {invoice_import_total} kr")
    print(f"Export: {exported_kwh} kWh | Credit: {invoice_export_total} kr")
    print(f"Rates (Öre): Transfer={transfer_rate}, Tax={tax_rate}, SpotBuy={spot_import_ore}")

    confirm = input("\nDoes this look correct? (y/n): ")
    if confirm.lower() != 'y':
        print("❌ Import cancelled.")
        return

    # 5. SAVE TO CSV
    # Create a dictionary with the exact column names from your CSV
    new_data = {
        'year': [input_year],
        'month': [input_month],
        'imported_kwh': [imported_kwh],
        'network_fee_monthly_sek': [network_fee],
        'transfer_fee_rate_ore': [transfer_rate],
        'tax_rate_ore': [tax_rate],
        'power_contract_monthly_sek': [contract_fee],
        'spot_price_import_ore': [spot_import_ore],
        'invoice_import_total_sek': [invoice_import_total],
        'exported_kwh': [exported_kwh],
        'grid_gain_rate_ore': [grid_gain_rate],
        'spot_price_export_ore': [spot_export_ore],
        'invoice_export_total_sek': [invoice_export_total]
    }

    new_df = pd.DataFrame(new_data)

    # Check if CSV exists. If so, append without header. If not, write with header.
    if os.path.exists(CSV_FILE):
        new_df.to_csv(CSV_FILE, mode='a', header=False, index=False)
    else:
        new_df.to_csv(CSV_FILE, mode='w', header=True, index=False)

    print("✅ Data appended to energy_data.csv successfully!")


if __name__ == "__main__":
    run_import()