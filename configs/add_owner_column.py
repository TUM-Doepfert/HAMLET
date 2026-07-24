import pandas as pd
from pathlib import Path
from typing import Dict, Optional

in_path = Path("/mnt/data/electricity.xlsx")
out_path = Path("/mnt/data/electricity_owner_filled.xlsx")

xls = pd.read_excel(in_path, sheet_name=None)

def get_sheet_name(target: str) -> str:
    for name in xls:
        if name.lower() == target.lower():
            return name
    raise KeyError(f"Sheet '{target}' not found. Available: {list(xls)}")

def find_bus_col(df: pd.DataFrame) -> str:
    for c in df.columns:
        if str(c).strip().lower() == "bus":
            return c
    raise KeyError("No 'bus' column found.")

def detect_index_col(df: pd.DataFrame) -> Optional[str]:
    if "Unnamed: 0" in df.columns:
        return "Unnamed: 0"
    for c in df.columns:
        if str(c).startswith("Unnamed:"):
            return c
    lc = {str(c).strip().lower(): c for c in df.columns}
    for key in ["index", "idx", "element", "id"]:
        if key in lc:
            return lc[key]
    return None  # fallback to df.index later

def find_inflexible_col(df: pd.DataFrame) -> str:
    candidates = ["loadtype", "load_type", "type", "category"]
    lc = {str(c).strip().lower(): c for c in df.columns}
    for key in candidates:
        if key in lc:
            return lc[key]
    for c in df.columns:
        if df[c].astype(str).str.lower().eq("inflexible-load").any():
            return c
    raise KeyError("Could not find the column indicating 'inflexible-load'.")

# Load sheets
load_name = get_sheet_name("load")
sgen_name = get_sheet_name("sgen")
load_df = xls[load_name].copy()
sgen_df = xls[sgen_name].copy()

bus_col_load = find_bus_col(load_df)
bus_col_sgen = find_bus_col(sgen_df)

idx_col_load = detect_index_col(load_df)

# Prepare element index for 'first' selection
if idx_col_load is None:
    load_df["_elem_index_numeric"] = load_df.reset_index().index
else:
    load_df["_elem_index_numeric"] = pd.to_numeric(load_df[idx_col_load], errors="coerce")

# Identify inflexible column
inflex_col = find_inflexible_col(load_df)
inflex_mask = load_df[inflex_col].astype(str).str.lower().eq("inflexible-load")

valid = inflex_mask & load_df[bus_col_load].notna() & load_df["_elem_index_numeric"].notna()

# Build mapping: bus -> smallest index of inflexible-load
mapping = (
    load_df.loc[valid, [bus_col_load, "_elem_index_numeric"]]
    .groupby(bus_col_load)["_elem_index_numeric"]
    .min()
    .dropna()
    .to_dict()
)

def set_owner(df: pd.DataFrame, bus_col: str) -> pd.DataFrame:
    out = df.copy()
    # Ensure an 'owner' column exists
    owner_col = next((c for c in out.columns if str(c).strip().lower() == "owner"), None)
    if owner_col is None:
        owner_col = "owner"
        out[owner_col] = pd.NA
    out[owner_col] = out[bus_col].map(mapping)  # stays <NA> if bus not in mapping
    return out

load_out = set_owner(load_df, bus_col_load).drop(columns=["_elem_index_numeric"], errors="ignore")
sgen_out = set_owner(sgen_df, bus_col_sgen)

# Save new workbook (update only load & sgen)
xls_out = xls.copy()
xls_out[load_name] = load_out
xls_out[sgen_name] = sgen_out

with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
    for name, df in xls_out.items():
        df.to_excel(writer, sheet_name=name, index=False)
