"""DuckDB warehouse. Raw tables are loaded as-is (strings); SQL views in sql/ do the modelling."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from .config import DB_PATH, WINDOW

SQL_DIR = Path(__file__).parent / "sql"


def connect(path: Path = DB_PATH) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path))


def load_frame(con: duckdb.DuckDBPyConnection, name: str, df: pd.DataFrame) -> None:
    con.register("_tmp", df)
    con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _tmp")
    con.unregister("_tmp")


def run_sql_file(con: duckdb.DuckDBPyConnection, filename: str) -> None:
    sql = (SQL_DIR / filename).read_text()
    sql = sql.replace("{{WINDOW_START}}", WINDOW.start.isoformat())
    sql = sql.replace("{{WINDOW_END}}", WINDOW.end.isoformat())
    con.execute(sql)
