"""Append deep-enrichment sheets to the workbook."""
import json
import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils.dataframe import dataframe_to_rows

wb = load_workbook("output/district16_dataset.xlsx")
sheets = {
    "مکانهای یکپارچه": pd.read_csv("output/master_places.csv"),
    "مترو GTFS": pd.read_csv("output/metro_stations.csv"),
    "خطوط مترو": pd.read_csv("output/metro_lines.csv"),
    "دسترسی": pd.read_csv("output/accessibility.csv"),
    "جمعیت": pd.read_csv("output/population_estimates.csv"),
}
for name, df in sheets.items():
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    for row in dataframe_to_rows(df, index=False, header=True):
        ws.append(row)
wb.save("output/district16_dataset.xlsx")
print(wb.sheetnames)
# also save boundary validation as a sheet
bv = json.load(open("output/boundary_validation.json", encoding="utf-8"))
wb2 = load_workbook("output/district16_dataset.xlsx")
if "اعتبارسنجی مرز" in wb2.sheetnames:
    del wb2["اعتبارسنجی مرز"]
ws = wb2.create_sheet("اعتبارسنجی مرز")
ws.append(["پارامتر", "مقدار"])
for k, v in bv.items():
    ws.append([k, v])
wb2.save("output/district16_dataset.xlsx")
print("ok")
