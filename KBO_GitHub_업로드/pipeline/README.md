# KBO 타자 연봉 ETL

저장소 루트의 PowerShell에서 실행한다. 통합 CSV를 `local_data/`에 두고, DuckDB 파일도 같은 폴더에 생성한다.

```powershell
python -m pip install -r pipeline/requirements.txt
python pipeline/etl.py --input "local_data/KBO_2001_2025_타격연봉_통합_id제거.csv" --db "local_data/KBO_ETL.duckdb"
```

원본과 정제 테이블을 갱신하고, 품질 검사·검토·분석 뷰를 만든다. 실행 결과로 원본, 정제, 검토, 분석 행 수를 출력한다. `Year`는 타격 성적 시즌이고 `Salary`는 다음 시즌 연봉이다.

## 모델 검증과 2027년 예측

ETL 실행 후 아래 명령으로 JupyterLab을 열고 `notebooks/모델_성능_평가.ipynb`를 위에서 아래로 실행한다.

```powershell
python -m pip install -r notebooks/requirements.txt
python -m jupyterlab
```

`local_data/` 입력 파일

| 단계 | 파일 |
| --- | --- |
| 모델 검증 | ETL에서 생성한 `KBO_ETL.duckdb` |
| 국내 선수 식별 | KBO 2024~2026년 구단별 소속선수 명단 XLSX (다운로드한 파일명 유지) |
| 2027년 예측 | `STATIZ_2026_타격_추출.csv`, `KBO_2024_2026_연봉.csv`, `KBO_2025_2026_타격연봉_통합.csv` |

2027년 예측용 타격·연봉 CSV에는 `STATIZ_Player_ID`가 필요하다. 평가 결과와 예측 CSV, CatBoost 모델은 `artifacts/`에 저장된다. 입력 및 생성 파일은 Git에서 제외한다.

## 기존 연봉 CSV 적재 예제

```powershell
python pipeline/load_salary.py --db kbo_salary.duckdb
```

기본 입력인 EUC-KR `데이터/연봉0125-1.csv`를 읽어 `stg_hitter_salary` 테이블을 교체한다. 완전 중복을 제거하고 키 충돌 수를 출력한다. 다른 전체 스냅샷은 `--source`로 지정한다.
