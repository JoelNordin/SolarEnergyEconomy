import pandas as pd

# Define Input and Output files
INPUT_FILE = 'raw_energy_production_day_kwh.csv'
OUTPUT_FILE = 'energy_production_day_kwh.csv'

# Read and store raw data from csv into the df (data-frame)
df = pd.read_csv(INPUT_FILE)

# Interpret date from raw data (DD.MM.YYYY)
df['Date'] = pd.to_datetime(df['Date'], format='%d.%m.%Y')

# Create columns for year, month and day in the df
df['year'] = df['Date'].dt.year
df['month'] = df['Date'].dt.month
df['day'] = df['Date'].dt.day

#Round values for energy production to 2 decimals for easier reading
df['energy_production_day_kwh'] = df['energy_production_day_kwh'].round(2)

# Reorder columns to fit expected format
df = df[['year', 'month', 'day', 'energy_production_day_kwh']]

# Create a monthly summary from the daily data
#monthly_df = df.groupby(['year','month']).sum('energy_production_day_kwh').reset_index()
#print(monthly_df.head())


# Export df to csv
df.to_csv(OUTPUT_FILE, index=False)