"""Date columns are recognised from their values, not just their names."""
import pandas as pd
import pytest

from app.loaders import read_tables


@pytest.mark.parametrize("col", ["week_start", "period", "flight_begin"])
def test_date_like_values_become_datetimes_whatever_the_column_is_called(tmp_path, col):
    f = tmp_path / "m.csv"
    pd.DataFrame({col: ["2025-01-06", "2025-01-13", "2025-01-20", "2025-01-27"], "spend": [1, 2, 3, 4]}).to_csv(f, index=False)
    (_, df), = read_tables(f)
    assert pd.api.types.is_datetime64_any_dtype(df[col])


def test_ids_and_codes_are_not_mistaken_for_dates(tmp_path):
    f = tmp_path / "m.csv"
    pd.DataFrame({"code": ["2025-A", "2025-B", "2024-C", "2023-D"], "sku": ["10-20-30", "11-22-33", "1-2-3", "4-5-6"]}).to_csv(f, index=False)
    (_, df), = read_tables(f)
    assert not pd.api.types.is_datetime64_any_dtype(df["code"])


def test_month_and_weekday_names_stay_categorical(tmp_path):
    f = tmp_path / "m.csv"
    pd.DataFrame({"month": ["may", "jun", "jul", "may", "aug"], "weekday": ["Mon", "Tue", "Wed", "Thu", "Fri"], "n": range(5)}).to_csv(f, index=False)
    (_, df), = read_tables(f)
    assert not pd.api.types.is_datetime64_any_dtype(df["month"])
    assert not pd.api.types.is_datetime64_any_dtype(df["weekday"])


def test_semicolon_delimited_bank_style_file_loads(tmp_path):
    f = tmp_path / "bank.csv"
    f.write_text('"age";"job";"balance";"y"\n58;"management";2143;"no"\n44;"technician";29;"yes"\n33;"admin.";2;"no"\n', encoding="utf-8")
    (_, df), = read_tables(f)
    assert list(df.columns) == ["age", "job", "balance", "y"] and len(df) == 3
