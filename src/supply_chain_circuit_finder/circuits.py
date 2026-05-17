"""Supply-chain line discovery and scoring."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from supply_chain_circuit_finder.identifiers import add_circuit_ids


LISTED_TYPES = {"KOSPI", "KOSDAQ", "KONEX", "NASDAQ", "NYSE"}


@dataclass(frozen=True)
class CircuitConfig:
    source_col: str = "corp_name"
    target_col: str = "cp_refined"
    min_nodes: int = 3
    max_nodes: int = 4
    include_self_loops: bool = False


def _join_sample(values: pd.Series, limit: int = 3) -> str:
    cleaned = [str(value).strip() for value in values.dropna() if str(value).strip()]
    return " | ".join(dict.fromkeys(cleaned[:limit]))


def _clean_text(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.strip()


def load_contract_edges(input_csv: Path, config: CircuitConfig) -> pd.DataFrame:
    """Load raw contracts and aggregate them into unique directed company edges."""
    df = pd.read_csv(input_csv, low_memory=False)
    required = {config.source_col, config.target_col}
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")

    work = df.copy()
    work["_source"] = _clean_text(work[config.source_col])
    work["_target"] = _clean_text(work[config.target_col])
    work = work[(work["_source"] != "") & (work["_target"] != "")]
    if not config.include_self_loops:
        work = work[work["_source"] != work["_target"]]

    if "contract_amount" in work.columns:
        work["contract_amount"] = pd.to_numeric(work["contract_amount"], errors="coerce").fillna(0)
    else:
        work["contract_amount"] = 0
    if "revenue_ratio" in work.columns:
        work["revenue_ratio"] = pd.to_numeric(work["revenue_ratio"], errors="coerce")
    else:
        work["revenue_ratio"] = pd.NA

    if "disclosure_date" in work.columns:
        work["disclosure_date"] = pd.to_datetime(work["disclosure_date"], errors="coerce")
    else:
        work["disclosure_date"] = pd.NaT

    agg = (
        work.groupby(["_source", "_target"], as_index=False)
        .agg(
            contract_count=("id", "size") if "id" in work.columns else (config.target_col, "size"),
            contract_amount_sum=("contract_amount", "sum"),
            revenue_ratio_max=("revenue_ratio", "max"),
            latest_disclosure_date=("disclosure_date", "max"),
            counterparty_sample=("counterparty", _join_sample)
            if "counterparty" in work.columns
            else (config.target_col, _join_sample),
            contract_name_sample=("contract_name", _join_sample)
            if "contract_name" in work.columns
            else (config.target_col, _join_sample),
            target_type=("cp_type", lambda s: _join_sample(s, limit=1))
            if "cp_type" in work.columns
            else (config.target_col, lambda _: ""),
        )
        .rename(columns={"_source": "source", "_target": "target"})
    )
    return agg


def _build_successors(edges: pd.DataFrame) -> dict[str, list[str]]:
    successors: dict[str, set[str]] = {}
    for source, target in edges[["source", "target"]].itertuples(index=False):
        successors.setdefault(source, set()).add(target)
    return {source: sorted(targets) for source, targets in successors.items()}


def _enumerate_paths(successors: dict[str, list[str]], config: CircuitConfig) -> list[tuple[str, ...]]:
    if config.min_nodes < 2 or config.max_nodes < config.min_nodes:
        raise ValueError("Require 2 <= min_nodes <= max_nodes")

    paths: list[tuple[str, ...]] = []

    def walk(path: tuple[str, ...]) -> None:
        if len(path) >= config.min_nodes:
            paths.append(path)
        if len(path) == config.max_nodes:
            return
        for next_node in successors.get(path[-1], []):
            if next_node in path:
                continue
            walk((*path, next_node))

    for start in sorted(successors):
        walk((start,))
    return paths


def _make_company_market_map(edges: pd.DataFrame) -> dict[str, str]:
    markets: dict[str, str] = {}
    for target, target_type in edges[["target", "target_type"]].itertuples(index=False):
        if str(target_type).strip():
            markets.setdefault(target, str(target_type).strip())
    return markets


def _edge_score(edge: pd.Series, reference_date: pd.Timestamp | None) -> float:
    amount_score = math.log1p(max(float(edge["contract_amount_sum"]), 0.0))
    count_score = math.log1p(max(float(edge["contract_count"]), 1.0)) * 3.0
    recency_score = 0.0
    latest = edge["latest_disclosure_date"]
    if reference_date is not None and pd.notna(latest):
        days = max((reference_date - latest).days, 0)
        recency_score = math.exp(-days / 365.0) * 10.0
    return amount_score + count_score + recency_score


def build_circuit_lines(
    edges: pd.DataFrame,
    config: CircuitConfig,
    hot_companies: set[str] | None = None,
) -> pd.DataFrame:
    """Create all simple directed lines and rank them by a proxy hotness score."""
    hot_companies = {company.strip() for company in (hot_companies or set()) if company.strip()}
    successors = _build_successors(edges)
    paths = _enumerate_paths(successors, config)
    edge_lookup = {
        (row.source, row.target): row._asdict()
        for row in edges.itertuples(index=False, name="Edge")
    }
    market_map = _make_company_market_map(edges)
    reference_date = edges["latest_disclosure_date"].max()
    if pd.isna(reference_date):
        reference_date = None

    rows: list[dict[str, object]] = []
    for path in paths:
        edge_rows = [pd.Series(edge_lookup[(path[i], path[i + 1])]) for i in range(len(path) - 1)]
        total_amount = sum(float(edge["contract_amount_sum"]) for edge in edge_rows)
        total_contracts = sum(int(edge["contract_count"]) for edge in edge_rows)
        revenue_ratios = [float(edge["revenue_ratio_max"]) for edge in edge_rows if pd.notna(edge["revenue_ratio_max"])]
        max_revenue_ratio = max(revenue_ratios) if revenue_ratios else pd.NA
        latest_dates = [edge["latest_disclosure_date"] for edge in edge_rows if pd.notna(edge["latest_disclosure_date"])]
        latest_date = max(latest_dates) if latest_dates else pd.NaT
        base_score = sum(_edge_score(edge, reference_date) for edge in edge_rows)
        hot_hits = [node for node in path if node in hot_companies]
        listed_nodes = [node for node in path if market_map.get(node) in LISTED_TYPES]
        hot_score = base_score + (25.0 * len(hot_hits)) + (3.0 * len(listed_nodes))
        rows.append(
            {
                "line": " -> ".join(path),
                "node_count": len(path),
                "company_1": path[0],
                "company_2": path[1] if len(path) > 1 else "",
                "company_3": path[2] if len(path) > 2 else "",
                "company_4": path[3] if len(path) > 3 else "",
                "total_contract_count": total_contracts,
                "total_contract_amount": total_amount,
                "max_revenue_ratio_pct": round(max_revenue_ratio, 4) if pd.notna(max_revenue_ratio) else "",
                "latest_disclosure_date": latest_date.date().isoformat() if pd.notna(latest_date) else "",
                "hot_company_count": len(hot_hits),
                "hot_companies_in_line": " | ".join(hot_hits),
                "listed_company_count": len(listed_nodes),
                "listed_companies_in_line": " | ".join(listed_nodes),
                "hot_score": round(hot_score, 4),
            }
        )

    result = pd.DataFrame(rows)
    if result.empty:
        return result
    result = result.sort_values(
        ["hot_score", "hot_company_count", "total_contract_amount", "total_contract_count"],
        ascending=[False, False, False, False],
    ).reset_index(drop=True)
    result.insert(0, "hot_rank", result.index + 1)
    result = add_circuit_ids(result)
    return result


def write_circuit_outputs(
    input_csv: Path,
    output_dir: Path,
    config: CircuitConfig,
    hot_companies: set[str] | None = None,
    top_n: int = 200,
) -> tuple[Path, Path, pd.DataFrame]:
    edges = load_contract_edges(input_csv, config)
    lines = build_circuit_lines(edges, config, hot_companies=hot_companies)
    output_dir.mkdir(parents=True, exist_ok=True)
    all_path = output_dir / "supply_chain_lines_all.csv"
    hot_path = output_dir / "supply_chain_lines_hot.csv"
    lines.to_csv(all_path, index=False, encoding="utf-8-sig")
    lines.head(top_n).to_csv(hot_path, index=False, encoding="utf-8-sig")
    return all_path, hot_path, lines
