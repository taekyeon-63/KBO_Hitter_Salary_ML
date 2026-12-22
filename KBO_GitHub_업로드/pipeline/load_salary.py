"""Load a complete KBO hitter salary CSV snapshot into DuckDB."""

import argparse
import csv
from pathlib import Path

import duckdb


DEFAULT_SOURCE = Path(__file__).resolve().parents[1] / "데이터" / "연봉0125-1.csv"
EXPECTED_COLUMNS = {"Year", "Team", "Name", "Salary", "Prev_Salary", "is_rookie"}


def read_salary_rows(source):
    with source.open(encoding="euc-kr", newline="") as file:
        reader = csv.DictReader(file)
        if set(reader.fieldnames or ()) != EXPECTED_COLUMNS:
            raise ValueError(f"Unexpected CSV columns in {source}")

        rows = []
        for row in reader:
            try:
                team = row["Team"].strip()
                name = row["Name"].strip()
                previous_salary = row["Prev_Salary"].strip()
                if not team or not name or None in row:
                    raise ValueError("Missing key or unexpected extra field")

                rows.append((
                    int(row["Year"]),
                    team,
                    name,
                    int(row["Salary"]),
                    None if previous_salary in {"", "NaN"} else int(previous_salary),
                    {"O": True, "X": False}[row["is_rookie"].strip()],
                ))
            except (AttributeError, KeyError, ValueError) as error:
                raise ValueError(f"{source}:{reader.line_num}: invalid salary row") from error
    if not rows:
        raise ValueError(f"No salary rows in {source}")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()

    rows = read_salary_rows(args.source)
    distinct_rows = list(dict.fromkeys(rows))

    with duckdb.connect(str(args.db)) as connection:
        connection.begin()
        connection.execute("""
            CREATE OR REPLACE TABLE stg_hitter_salary (
                season INTEGER NOT NULL,
                team VARCHAR NOT NULL,
                player_name VARCHAR NOT NULL,
                salary BIGINT NOT NULL,
                previous_salary BIGINT,
                is_rookie BOOLEAN NOT NULL
            )
        """)
        connection.executemany(
            "INSERT INTO stg_hitter_salary VALUES (?, ?, ?, ?, ?, ?)", distinct_rows
        )
        key_collisions = connection.execute("""
            SELECT count(*) FROM (
                SELECT season, team, player_name
                FROM stg_hitter_salary
                GROUP BY season, team, player_name
                HAVING count(*) > 1
            ) AS collisions
        """).fetchone()[0]
        connection.commit()

    print(f"Input rows: {len(rows):,}")
    print(f"Loaded rows: {len(distinct_rows):,}")
    print(f"Duplicate rows after normalization: {len(rows) - len(distinct_rows):,}")
    print(f"Non-unique season/team/player keys: {key_collisions:,}")


if __name__ == "__main__":
    main()
