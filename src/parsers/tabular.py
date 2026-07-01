from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def parse_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    if df.shape[1] == 1:
        # some exports prepend a one-cell title line before the real header
        retry = pd.read_csv(path, skiprows=1)
        if retry.shape[1] > 1:
            return retry
    return df


def parse_excel(path: Path) -> pd.DataFrame:
    sheets = pd.read_excel(path, sheet_name=None)
    if len(sheets) == 1:
        return next(iter(sheets.values()))
    for sheet_name, df in sheets.items():
        df["_sheet"] = sheet_name
    return pd.concat(sheets.values(), ignore_index=True)


def parse_json(path: Path) -> pd.DataFrame:
    data = json.loads(Path(path).read_text())
    return pd.json_normalize(data)
