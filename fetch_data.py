import pyodbc
import pandas as pd
import json
import sys
import os
from dotenv import load_dotenv

load_dotenv()

# Database connection from .env
conn_str = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    f"SERVER={os.getenv('DB_SERVER')};"
    f"DATABASE={os.getenv('DB_NAME')};"
    f"UID={os.getenv('DB_USER')};"
    f"PWD={os.getenv('DB_PASS')};"
)

print("Connecting to database...")
try:
    conn = pyodbc.connect(conn_str, timeout=30)
    print("Connected successfully!")
except Exception as e:
    print(f"Connection error: {e}")
    # Try alternate driver
    try:
        conn_str = conn_str.replace("ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server")
        conn_str += "TrustServerCertificate=yes;"
        conn = pyodbc.connect(conn_str, timeout=30)
        print("Connected with Driver 18!")
    except Exception as e2:
        print(f"Driver 18 also failed: {e2}")
        # List available drivers
        drivers = [d for d in pyodbc.drivers()]
        print(f"Available drivers: {drivers}")
        sys.exit(1)

# Query customer territory/sales data
print("Fetching customer territory data...")
query_territory = """
SELECT [CustomerID], [CustomerCode], [CustomerName], [CustomerEmail],
       [CustomerType], [SupervisorName], [SupervisorEmployeeCode],
       [TerritoryCode], [SalesmanName], [SalesmanEmployeeCode]
FROM [SonicData_Atyab].[dbo].[vw_CustomerTerritorySalesReport]
"""
df_territory = pd.read_sql(query_territory, conn)
print(f"  Got {len(df_territory)} territory records")

# Query GPS data
print("Fetching GPS data...")
query_gps = """
SELECT [CustomerID], [OutletID], [CustomerCode], [Barcode],
       [Phone], [GPSLatitude], [GPSLongitude],
       [StreetAddress], [Inactive]
FROM [SonicData_Atyab].[dbo].[CustomerOutlet]
WHERE [GPSLatitude] IS NOT NULL AND [GPSLongitude] IS NOT NULL
  AND [GPSLatitude] != 0 AND [GPSLongitude] != 0
"""
df_gps = pd.read_sql(query_gps, conn)
print(f"  Got {len(df_gps)} GPS records")

conn.close()

# Merge datasets on CustomerCode
print("Merging datasets...")
df_merged = pd.merge(df_gps, df_territory, on='CustomerCode', how='inner', suffixes=('', '_territory'))

# Clean up - drop duplicate CustomerID column if exists
if 'CustomerID_territory' in df_merged.columns:
    df_merged.drop(columns=['CustomerID_territory'], inplace=True)

# Convert lat/lng to float, filter invalid
df_merged['GPSLatitude'] = pd.to_numeric(df_merged['GPSLatitude'], errors='coerce')
df_merged['GPSLongitude'] = pd.to_numeric(df_merged['GPSLongitude'], errors='coerce')
df_merged = df_merged.dropna(subset=['GPSLatitude', 'GPSLongitude'])
df_merged = df_merged[(df_merged['GPSLatitude'] != 0) & (df_merged['GPSLongitude'] != 0)]

print(f"  Merged dataset: {len(df_merged)} records with valid GPS")

# Fill NaN values
df_merged = df_merged.fillna('')

# Build JSON for map
customers = []
for _, row in df_merged.iterrows():
    customers.append({
        'customerCode': str(row['CustomerCode']),
        'customerName': str(row['CustomerName']),
        'lat': float(row['GPSLatitude']),
        'lng': float(row['GPSLongitude']),
        'supervisorName': str(row['SupervisorName']),
        'territoryCode': str(row['TerritoryCode']),
        'salesmanName': str(row['SalesmanName']),
        'customerType': str(row['CustomerType']),
        'phone': str(row['Phone']),
        'streetAddress': str(row['StreetAddress']),
        'inactive': bool(row['Inactive']) if row['Inactive'] != '' else False,
    })

# Get unique filter values
supervisors = sorted(set(c['supervisorName'] for c in customers if c['supervisorName']))
territories = sorted(set(c['territoryCode'] for c in customers if c['territoryCode']))

data = {
    'customers': customers,
    'supervisors': supervisors,
    'territories': territories,
    'totalCount': len(customers)
}

with open('d:/Customer Map/data.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False)

print(f"\nExported {len(customers)} customers to data.json")
print(f"Unique supervisors: {len(supervisors)}")
print(f"Unique territories: {len(territories)}")
print("Done!")
