"""Stable identifiers for supply-chain circuit lines."""

from __future__ import annotations

import hashlib
import re
from typing import Any

import pandas as pd


def _digest(value: Any, size: int = 3) -> str:
    text = str(value or "").strip().encode("utf-8")
    return hashlib.blake2s(text, digest_size=size).hexdigest().upper()


def _normalize_code(value: Any) -> str:
    code = str(value or "").strip()
    if not code or code.lower() == "nan":
        return ""
    if code.isdigit():
        return code.zfill(6)
    normalized = re.sub(r"[^0-9A-Za-z]", "", code.upper())
    return normalized[:8]


def _first_company_code(company: str, company_code_map: dict[str, str]) -> str:
    code = _normalize_code(company_code_map.get(company, ""))
    if code:
        return code
    return f"PVT{_digest(company, size=2)}"


def add_circuit_ids(lines: pd.DataFrame, company_code_map: dict[str, str] | None = None) -> pd.DataFrame:
    """Attach stable, readable IDs like SCF-005930-3N-000123-A1B2C3."""
    if lines.empty or "line" not in lines.columns:
        return lines.copy()

    company_code_map = company_code_map or {}
    out = lines.copy()
    first_companies = out.get("company_1", pd.Series("", index=out.index)).fillna("").astype(str).str.strip()
    start_codes = first_companies.apply(lambda company: _first_company_code(company, company_code_map))
    node_counts = pd.to_numeric(out.get("node_count", pd.Series(0, index=out.index)), errors="coerce").fillna(0).astype(int)
    line_hashes = out["line"].fillna("").astype(str).apply(lambda value: _digest(value, size=3))

    stable_order = (
        pd.DataFrame(
            {
                "_start_code": start_codes,
                "_node_count": node_counts,
                "_line": out["line"].fillna("").astype(str),
            },
            index=out.index,
        )
        .sort_values(["_start_code", "_node_count", "_line"], kind="mergesort")
        .index
    )
    serial_by_index = {idx: serial for serial, idx in enumerate(stable_order, start=1)}

    circuit_ids = [
        f"SCF-{start_codes.loc[idx]}-{int(node_counts.loc[idx])}N-{serial_by_index[idx]:06d}-{line_hashes.loc[idx]}"
        for idx in out.index
    ]

    if "circuit_id" in out.columns:
        out = out.drop(columns=["circuit_id"])
    out.insert(0, "circuit_id", circuit_ids)
    return out
