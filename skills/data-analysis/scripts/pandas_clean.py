"""Basic pandas CSV cleaning example with controlled input errors.

Run ``python pandas_clean.py [input.csv]`` (defaults to ``data.csv``).
"""
import argparse
import csv
import errno
import io
import sys
from pathlib import Path
from typing import Sequence

import pandas as pd
from pandas.errors import EmptyDataError, ParserError

EXIT_SUCCESS = 0
EXIT_INPUT_ERROR = 2
EXIT_PROCESSING_ERROR = 3


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Clean and summarize a CSV file.")
    parser.add_argument("input", nargs="?", default="data.csv",
                        help="CSV input path (default: data.csv)")
    return parser.parse_args(argv)


def load_csv(input_path: str) -> pd.DataFrame:
    path = Path(input_path)
    try:
        with path.open("r", encoding="utf-8", newline="") as source:
            contents = source.read()
        if not contents.strip():
            raise EmptyDataError
        rows = csv.reader(io.StringIO(contents, newline=""), strict=True)
        expected_fields = None
        for row in rows:
            if not row:
                continue
            if expected_fields is None:
                expected_fields = len(row)
                if expected_fields == 0:
                    raise EmptyDataError
            elif len(row) != expected_fields:
                raise ParserError("Inconsistent CSV row width")
        if expected_fields is None:
            raise EmptyDataError
        return pd.read_csv(io.StringIO(contents), encoding="utf-8")
    except FileNotFoundError:
        raise ValueError("Input file was not found.") from None
    except PermissionError:
        raise ValueError(
            "Input file cannot be read due to permissions.") from None
    except IsADirectoryError:
        raise ValueError("Input path must refer to a CSV file.") from None
    except UnicodeDecodeError:
        raise ValueError("Input file is not valid UTF-8 text.") from None
    except EmptyDataError:
        raise ValueError(
            "Input CSV is empty or has no readable header.") from None
    except ParserError:
        raise ValueError(
            "Input CSV is malformed and could not be parsed.") from None
    except csv.Error:
        raise ValueError(
            "Input CSV is malformed and could not be parsed.") from None
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EPERM):
            raise ValueError(
                "Input file cannot be read due to permissions.") from None
        raise ValueError("Input file could not be read.") from None


def clean_and_report(df: pd.DataFrame) -> None:
    print("df_shape", df.shape)
    print("df_dtypes", df.dtypes)

    # Drop fully null columns.
    df = df.dropna(axis=1, how="all")
    print("df_shape_after_drop_all_null_cols", df.shape)

    # Fill or drop nulls in key columns (customise columns).
    # df = df.dropna(subset=["required_col"])
    # df["optional_col"] = df["optional_col"].fillna(0)

    # Normalise column names (optional).
    df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")
    print("df_columns", list(df.columns))

    # Deduplicate (optional).
    before = len(df)
    df = df.drop_duplicates()
    print("rows_dropped_duplicates", before - len(df))

    # Sample output.
    print("df_head", df.head())


def _report_processing_error() -> int:
    print("Error: CSV data could not be processed.", file=sys.stderr)
    return EXIT_PROCESSING_ERROR


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        df = load_csv(args.input)
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    try:
        clean_and_report(df)
    except (ValueError, TypeError, pd.errors.ParserError):
        return _report_processing_error()
    return EXIT_SUCCESS


if __name__ == "__main__":
    raise SystemExit(main())
