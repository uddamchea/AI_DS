"""Read user uploads into cleaned pandas DataFrames."""
from __future__ import annotations

import csv
import datetime
import decimal
import json
import re
import warnings
from pathlib import Path

import pandas as pd

# Names the analysis namespace already uses; datasets must not shadow them.
RESERVED = {
    "df", "dfs", "pd", "np", "plt", "sns", "sm", "smf", "stats",
    "show_table", "export", "PALETTE", "OUTPUT_DIR",
}
DATE_HINT = re.compile(r"(date|time|timestamp|_at$|^dt_|day$|month$)", re.I)


def safe_name(stem: str, taken: set[str] | list[str] = ()) -> str:
    """Turn a file name into a valid, unique Python identifier."""
    base = re.sub(r"\W+", "_", stem).strip("_").lower() or "data"
    if base[0].isdigit():
        base = f"d_{base}"
    if base in RESERVED:
        base = f"{base}_data"
    name, i = base, 2
    while name in taken:
        name = f"{base}_{i}"
        i += 1
    return name


def _sniff_delimiter(path: Path, encoding: str) -> str:
    with open(path, "r", encoding=encoding, errors="replace") as f:
        sample = f.read(8192)
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        return ","


def _read_delimited(path: Path, sep: str | None) -> pd.DataFrame:
    for enc in ("utf-8-sig", "latin-1"):  # latin-1 accepts any byte, so it is the last resort
        try:
            delim = sep or _sniff_delimiter(path, enc)
            return pd.read_csv(path, sep=delim, encoding=enc, low_memory=False)
        except UnicodeDecodeError:
            continue
    raise ValueError("Could not decode the file as text.")


def _read_json(path: Path) -> pd.DataFrame:
    for kwargs in ({}, {"lines": True}):
        try:
            return pd.read_json(path, **kwargs)
        except ValueError:
            pass
    with open(path, encoding="utf-8") as f:
        obj = json.load(f)
    if isinstance(obj, dict):
        for value in obj.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return pd.json_normalize(value)
    return pd.json_normalize(obj)


_DATE_VALUE = re.compile(r"^\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}([ T]\d{1,2}:\d{2}.*)?|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\s*$")


_CALENDAR_NAME = re.compile(
    r"^\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)[a-z]*\.?\s*$", re.I)


def _is_calendar_names(s: pd.Series) -> bool:
    """Month or weekday names ("may", "Tuesday") are categories, not dates, even though pandas can parse them."""
    sample = s.dropna().astype(str).head(200)
    return len(sample) >= 3 and sample.map(lambda v: bool(_CALENDAR_NAME.match(v))).mean() >= 0.9


def _looks_like_dates(s: pd.Series) -> bool:
    """True when almost every sampled value is written like a date (2025-01-06, 1/6/2025...)."""
    sample = s.dropna().astype(str).head(50)
    return len(sample) >= 3 and sample.map(lambda v: bool(_DATE_VALUE.match(v))).mean() >= 0.9


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
    for col in df.columns:
        s = df[col]
        if s.dtype == object:   # Parquet/Excel decimals and plain dates arrive as Python objects
            first = s.dropna().head(50)
            if len(first) and first.map(lambda v: isinstance(v, decimal.Decimal)).all():
                df[col] = pd.to_numeric(s.map(lambda v: None if v is None else float(v)), errors="coerce")
                continue
            if len(first) and first.map(lambda v: isinstance(v, (datetime.date, datetime.datetime))).all():
                df[col] = pd.to_datetime(s, errors="coerce")
                continue
        is_text = s.dtype == object or pd.api.types.is_string_dtype(s)
        if is_text and not _is_calendar_names(s) and (DATE_HINT.search(col) or _looks_like_dates(s)):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parsed = pd.to_datetime(s, errors="coerce")
            present = s.notna().sum()
            if present and parsed.notna().sum() / present >= 0.8:
                df[col] = parsed
    return df


def read_tables(path: Path) -> list[tuple[str, pd.DataFrame]]:
    """Return [(name, DataFrame)]. Excel workbooks yield one entry per non-empty sheet."""
    ext, stem = path.suffix.lower(), path.stem
    if ext == ".csv" or ext == ".txt":
        frames = [(stem, _read_delimited(path, None))]
    elif ext == ".tsv":
        frames = [(stem, _read_delimited(path, "\t"))]
    elif ext in (".xlsx", ".xls"):
        sheets = pd.read_excel(path, sheet_name=None)
        non_empty = {k: v for k, v in sheets.items() if not v.dropna(how="all").empty}
        frames = [
            (stem if len(non_empty) == 1 else f"{stem}_{sheet}", d)
            for sheet, d in non_empty.items()
        ]
    elif ext == ".json":
        frames = [(stem, _read_json(path))]
    elif ext == ".parquet":
        frames = [(stem, pd.read_parquet(path))]
    else:
        raise ValueError(f"Unsupported file type: {ext or 'unknown'}")

    tables = [(name, _clean(df)) for name, df in frames]
    tables = [(n, d) for n, d in tables if not d.empty]
    if not tables:
        raise ValueError("The file contains no data rows.")
    return tables
