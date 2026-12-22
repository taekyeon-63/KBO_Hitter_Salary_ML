from pathlib import Path
import argparse
import duckdb
import pandas as pd


# Transform: 데이터 정제
def clean_data(raw):

    df = raw.drop_duplicates().copy()

    # 확인된 이주형 출생연도 오류 수정
    correction = (
        df["Year"].eq(2025)
        & df["Name"].eq("이주형")
        & df["Team"].eq("HEROES")
        & df["PA"].eq(17)
    )

    df.loc[correction, "Birth"] = 2002
    df["Age"] = df["Year"] - df["Birth"]

    player_keys = ["Year", "Name", "Birth"]
    duplicate_keys = ["Year", "Name", "Team", "Birth"]

    # 전년도 연봉 참조 데이터 생성
    previous = df[player_keys + ["Salary"]].drop_duplicates()

    previous = previous.drop_duplicates(
        player_keys,
        keep=False
    )

    previous["Year"] += 1

    previous = previous.rename(
        columns={"Salary": "Expected_Prev"}
    )

    df = df.merge(
        previous,
        on=player_keys,
        how="left",
        validate="m:1"
    )

    # 중복 데이터 해결
    duplicates = df[
        df.duplicated(duplicate_keys, keep=False)
    ]

    remove_indices = []

    for _, group in duplicates.groupby(duplicate_keys):

        comparison = group.drop(
            columns=["Prev_Salary", "Expected_Prev"]
        )

        if (
            len(comparison.drop_duplicates()) == 1
            and group["Expected_Prev"].notna().all()
        ):
            correct = group["Prev_Salary"].eq(
                group["Expected_Prev"]
            )

            if correct.sum() == 1:
                remove_indices.extend(
                    group.index[~correct]
                )

    df = df.drop(index=remove_indices).reset_index(drop=True)

    # 전년도 연봉 결측값 보완
    df["Prev_Salary"] = df["Prev_Salary"].fillna(
        df["Expected_Prev"]
    )

    return df.drop(columns="Expected_Prev")


# Load: 데이터베이스 적재 및 품질 검증
def load_database(raw, cleaned, db_path):

    with duckdb.connect(str(db_path)) as conn:

        conn.register("raw_df", raw)
        conn.register("cleaned_df", cleaned)

        conn.begin()

        conn.execute("""
            CREATE OR REPLACE TABLE raw_hitter_salary AS
            SELECT * FROM raw_df
        """)

        conn.execute("""
            CREATE OR REPLACE TABLE cleaned_hitter_salary AS
            SELECT * FROM cleaned_df
        """)

        # 데이터 품질 검증 뷰
        conn.execute("""
            CREATE OR REPLACE VIEW hitter_salary_quality AS
            SELECT *,
                COUNT(*) OVER (
                    PARTITION BY Year, Name, Team, Birth
                ) > 1 AS has_duplicate,

                Prev_Salary IS NULL AS missing_prev_salary,

                (
                    AVG IS NULL
                    OR OBP IS NULL
                    OR SLG IS NULL
                    OR OPS IS NULL
                    OR "R/ePA" IS NULL
                    OR "wRC+" IS NULL
                ) AS missing_batting_rate

            FROM cleaned_hitter_salary
        """)

        # 추가 검토 대상
        conn.execute("""
            CREATE OR REPLACE VIEW hitter_salary_review AS
            SELECT *
            FROM hitter_salary_quality
            WHERE has_duplicate
               OR missing_prev_salary
               OR missing_batting_rate
        """)

        # 분석용 데이터
        conn.execute("""
            CREATE OR REPLACE VIEW hitter_salary_analysis AS
            SELECT * EXCLUDE (
                has_duplicate,
                missing_prev_salary,
                missing_batting_rate
            )
            FROM hitter_salary_quality
            WHERE NOT (
                has_duplicate
                OR missing_prev_salary
                OR missing_batting_rate
            )
        """)

        # 최종 처리 결과
        counts = conn.execute("""
            SELECT
                (SELECT COUNT(*) FROM raw_hitter_salary)
                    AS raw_rows,
                (SELECT COUNT(*) FROM cleaned_hitter_salary)
                    AS cleaned_rows,
                (SELECT COUNT(*) FROM hitter_salary_review)
                    AS review_rows,
                (SELECT COUNT(*) FROM hitter_salary_analysis)
                    AS analysis_rows
        """).df()

        # 데이터 건수 정합성 검증
        assert (
            counts.loc[0, "cleaned_rows"]
            == counts.loc[0, "review_rows"]
            + counts.loc[0, "analysis_rows"]
        )

        conn.commit()

        return counts


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input", type=Path, required=True
    )
    parser.add_argument(
        "--db", type=Path, required=True
    )

    args = parser.parse_args()

    # Extract: 입력 데이터 불러오기
    raw = pd.read_csv(args.input)

    # Transform
    cleaned = clean_data(raw)

    # Load
    counts = load_database(
        raw, cleaned, args.db
    )

    print(counts.to_string(index=False))


if __name__ == "__main__":
    main()
