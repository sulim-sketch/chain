"""엔트리포인트."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from supply_chain_circuit_finder import __version__
from supply_chain_circuit_finder.circuits import CircuitConfig, write_circuit_outputs
from supply_chain_circuit_finder.prices import (
    enrich_output_with_prices,
    extract_line_companies,
    fetch_price_returns,
    load_price_returns,
)


PACKAGE_INPUT = Path(__file__).resolve().parents[2] / "data" / "raw" / "single_contract.csv"
DEFAULT_INPUT = PACKAGE_INPUT if PACKAGE_INPUT.exists() else Path(r"E:\CORE16_왕십리\공급망회로찾기\single_contract.csv")


def _parse_hot_companies(value: str | None) -> set[str]:
    if not value:
        return set()
    return {item.strip() for item in value.split(",") if item.strip()}


def cli() -> None:
    parser = argparse.ArgumentParser(description="공급망회로찾기")
    parser.add_argument("--version", action="store_true", help="버전 출력")
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help="계약 CSV 경로",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed"),
        help="결과 CSV 저장 폴더",
    )
    parser.add_argument(
        "--hot-companies",
        default="",
        help="핫한 기업명 콤마 구분 목록. 예: 삼성전자,SK하이닉스",
    )
    parser.add_argument("--min-nodes", type=int, default=3, help="회로선 최소 기업 수")
    parser.add_argument("--max-nodes", type=int, default=4, help="회로선 최대 기업 수")
    parser.add_argument("--top-n", type=int, default=200, help="핫 회로선 출력 개수")
    parser.add_argument("--price-csv", type=Path, help="10거래일 수익률 또는 주가 시계열 CSV")
    parser.add_argument(
        "--fetch-prices",
        action="store_true",
        help="KRX/yfinance에서 최근 10거래일 수익률을 가져와 핫 회로선을 재정렬",
    )
    parser.add_argument(
        "--include-self-loops",
        action="store_true",
        help="정제 결과 자기 자신으로 연결된 엣지도 포함",
    )
    args = parser.parse_args()
    if args.version:
        print(__version__)
        return

    config = CircuitConfig(
        min_nodes=args.min_nodes,
        max_nodes=args.max_nodes,
        include_self_loops=args.include_self_loops,
    )
    all_path, hot_path, lines = write_circuit_outputs(
        input_csv=args.input,
        output_dir=args.output_dir,
        config=config,
        hot_companies=_parse_hot_companies(args.hot_companies),
        top_n=args.top_n,
    )
    if args.price_csv:
        returns = load_price_returns(args.price_csv)
        all_path, hot_path, lines = enrich_output_with_prices(args.output_dir, returns, top_n=args.top_n)
    elif args.fetch_prices:
        returns = fetch_price_returns(extract_line_companies(lines, max_companies=1000))
        price_path = args.output_dir / "price_returns_10d.csv"
        returns.to_csv(price_path, index=False, encoding="utf-8-sig")
        all_path, hot_path, lines = enrich_output_with_prices(args.output_dir, returns, top_n=args.top_n)
    print(f"전체 회로선: {len(lines):,}개")
    print(f"전체 리스트: {all_path}")
    print(f"핫 회로선: {hot_path}")
    hot_lines = pd.read_csv(hot_path, low_memory=False) if hot_path.exists() else pd.DataFrame()
    print(f"조건 충족 핫 회로선: {len(hot_lines):,}개")
    if not hot_lines.empty:
        top = hot_lines.iloc[0]
        score_name = "price_hot_score" if "price_hot_score" in lines.columns else "hot_score"
        print(f"1위 회로선: {top['line']} ({score_name}={top[score_name]})")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
