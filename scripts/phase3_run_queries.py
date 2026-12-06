"""Phase 3 - Run every query in sql/queries.sql.

Prints each result and saves it as a CSV in data/sql_results/ (handy for screenshots and the README).

Run (from the 'workplace' folder, after phase3_build_database.py):
    python3 scripts/phase3_run_queries.py
"""

import re
import sqlite3
from pathlib import Path

import pandas as pd

DB_FILE = Path("data/mind_the_workplace.db")
QUERIES_FILE = Path("sql/queries.sql")
OUT_DIR = Path("data/sql_results")


def split_queries(text):
    """Cut the file into (id, title, sql) pieces. Each query starts with a line like '-- Q3: title'."""
    parts = re.split(r"^-- (Q\d+): (.*)$", text, flags=re.MULTILINE)
    # parts = [text before Q1, id, title, sql, id, title, sql, ...]
    return [(parts[i], parts[i + 1].strip(), parts[i + 2].strip().rstrip(";"))
            for i in range(1, len(parts), 3)]


def main():
    for needed in [DB_FILE, QUERIES_FILE]:
        if not needed.exists():
            raise SystemExit(f"Missing file: {needed}  (run phase3_build_database.py first, from the 'workplace' folder)")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 200, "display.max_columns", 20)
    conn = sqlite3.connect(DB_FILE)

    for query_id, title, sql in split_queries(QUERIES_FILE.read_text(encoding="utf-8")):
        print(f"\n=== {query_id}: {title} ===")
        try:
            result = pd.read_sql_query(sql, conn)
        except Exception as error:
            print(f"  QUERY FAILED: {error}")
            continue
        print(result.to_string(index=False))
        result.to_csv(OUT_DIR / f"{query_id}.csv", index=False)

    conn.close()
    print(f"\nDone. Results saved in {OUT_DIR.resolve()}")


if __name__ == "__main__":
    main()
