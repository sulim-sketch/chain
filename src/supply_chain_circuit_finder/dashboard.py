"""Flask dashboard for supply-chain circuit lines."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd
from flask import Flask, Response, redirect, render_template, request, send_file, url_for

from supply_chain_circuit_finder.circuits import CircuitConfig, write_circuit_outputs
from supply_chain_circuit_finder.identifiers import add_circuit_ids
from supply_chain_circuit_finder.main import DEFAULT_INPUT, _parse_hot_companies
from supply_chain_circuit_finder.prices import (
    enrich_output_with_prices,
    extract_line_companies,
    fetch_price_returns,
    load_price_returns,
)


PACKAGE_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "data" / "output"
LEGACY_OUTPUT_DIR = Path(r"E:\CORE16_왕십리\공급망회로찾기\output")
DEFAULT_OUTPUT_DIR = Path(
    os.environ.get("SCF_OUTPUT_DIR")
    or (PACKAGE_OUTPUT_DIR if (PACKAGE_OUTPUT_DIR / "supply_chain_lines_all.csv").exists() else LEGACY_OUTPUT_DIR)
)
CUSTOM_CATEGORIES = [
    {
        "id": "healthcare",
        "label": "건강관리",
        "keywords": ["바이오", "제약", "헬스", "의료", "병원", "셀트리온", "삼성바이오", "유한", "한미약품", "큐라티스", "인벤티지랩", "씨젠", "휴젤"],
    },
    {
        "id": "machinery",
        "label": "기계",
        "keywords": ["기계", "장비", "로봇", "건설기계", "공작", "두산밥캣", "에스에프에이", "원익", "풍력"],
    },
    {
        "id": "semiconductor",
        "label": "반도체",
        "keywords": ["반도체", "삼성전자", "SK하이닉스", "하이닉스", "Micron", "테스", "원익", "엘오티베큠", "주성", "테크윙", "네오셈", "파두", "HBM"],
    },
    {
        "id": "defense",
        "label": "방산",
        "keywords": ["방산", "방위", "LIG넥스원", "한화에어로스페이스", "현대로템", "한화오션", "한국항공우주", "KAI", "풍산", "STX엔진", "방위사업청", "빅텍"],
    },
    {
        "id": "auto",
        "label": "자동차",
        "keywords": ["자동차", "현대차", "기아", "현대모비스", "HL만도", "한온", "현대위아", "모트렉스", "전기차", "차량"],
    },
    {
        "id": "electric",
        "label": "전기",
        "keywords": ["전기", "전력", "한국전력", "LS", "효성중공업", "HD현대일렉트릭", "일진전기", "대한전선", "제룡", "변압", "전선", "배전", "발전"],
    },
    {
        "id": "electronic_parts",
        "label": "전자부품",
        "keywords": ["전자부품", "PCB", "디스플레이", "OLED", "삼성디스플레이", "LG디스플레이", "비에이치", "이수페타시스", "대덕전자", "인터플렉스", "카메라", "모듈", "센서", "MLCC"],
    },
    {
        "id": "shipbuilding",
        "label": "조선",
        "keywords": ["조선", "선박", "조선해양", "한화오션", "HD현대중공업", "삼성중공업", "HD현대미포", "HD현대삼호", "대우조선", "LNG선"],
    },
    {
        "id": "telecom_equipment",
        "label": "통신장비",
        "keywords": ["통신", "5G", "네트워크", "RF", "안테나", "광케이블", "대한광통신", "쏠리드", "케이엠더블유", "RFHIC", "코위버", "유비쿼스", "이노와이어리스"],
    },
    {
        "id": "chemical",
        "label": "화학",
        "keywords": ["화학", "케미칼", "석유", "정유", "유화", "S-Oil", "롯데케미칼", "대한유화", "금호미쓰이", "남해화학", "KG케미칼", "효성화학"],
    },
]
THEME_CATEGORIES = [
    {
        "id": "ai_power_infra",
        "label": "AI전력 인프라",
        "keywords": [
            "AI",
            "인공지능",
            "데이터센터",
            "전력",
            "전기",
            "변압",
            "전선",
            "배전",
            "송전",
            "효성중공업",
            "HD현대일렉트릭",
            "LS",
            "대한전선",
            "일진전기",
            "제룡",
            "한국전력",
        ],
    },
    {
        "id": "game",
        "label": "게임",
        "keywords": ["게임", "크래프톤", "엔씨소프트", "넷마블", "펄어비스", "위메이드", "카카오게임즈", "컴투스", "네오위즈"],
    },
    {
        "id": "optical_cable",
        "label": "광케이블",
        "keywords": ["광케이블", "광통신", "광섬유", "대한광통신", "코위버", "우리로", "옵티시스", "유비쿼스", "쏠리드"],
    },
    {
        "id": "copper",
        "label": "구리",
        "keywords": ["구리", "동", "전선", "LS", "LS전선", "대한전선", "풍산", "이구산업", "대창", "서원", "KBI메탈"],
    },
    {
        "id": "military_drone_robot",
        "label": "군용 드론/로봇",
        "keywords": [
            "드론",
            "로봇",
            "무인",
            "군용",
            "방산",
            "방위",
            "현대로템",
            "LIG넥스원",
            "한화에어로스페이스",
            "한국항공우주",
            "레인보우로보틱스",
            "두산로보틱스",
            "유진로봇",
        ],
    },
    {
        "id": "gold",
        "label": "금",
        "keywords": ["금", "귀금속", "골드", "광산", "고려아연", "LS MnM", "풍산"],
    },
]


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _read_lines(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    lines = pd.read_csv(path, low_memory=False, on_bad_lines="skip")
    if "circuit_id" not in lines.columns and "line" in lines.columns:
        lines = add_circuit_ids(lines)
    return lines


def _fmt_amount(value: Any) -> str:
    num = pd.to_numeric(value, errors="coerce")
    if pd.isna(num):
        return "-"
    num = float(num)
    if abs(num) >= 1_0000_0000_0000:
        return f"{num / 1_0000_0000_0000:.1f}조"
    if abs(num) >= 1_0000_0000:
        return f"{num / 1_0000_0000:.1f}억"
    return f"{num:,.0f}"


def _fmt_number(value: Any, digits: int = 1) -> str:
    num = pd.to_numeric(value, errors="coerce")
    if pd.isna(num):
        return "-"
    return f"{float(num):,.{digits}f}"


def _fmt_percent(value: Any) -> str:
    num = pd.to_numeric(value, errors="coerce")
    if pd.isna(num):
        return "-"
    return f"{float(num):,.2f}%"


def _labels_for(row: pd.Series, definitions: list[dict[str, Any]]) -> list[str]:
    text_parts = [str(row.get("line", ""))]
    for col in ["listed_companies_in_line", "price_hot_companies"]:
        value = row.get(col, "")
        if pd.notna(value):
            text_parts.append(str(value))
    text = " ".join(text_parts).lower()
    labels: list[str] = []
    for category in definitions:
        keywords = [str(keyword).lower() for keyword in category["keywords"]]
        if any(keyword in text for keyword in keywords):
            labels.append(str(category["label"]))
    return labels


def _with_taxonomies(lines: pd.DataFrame) -> pd.DataFrame:
    if lines.empty:
        return lines.copy()
    categorized = lines.copy()
    categorized["custom_categories"] = categorized.apply(lambda row: " | ".join(_labels_for(row, CUSTOM_CATEGORIES)), axis=1)
    categorized["theme_categories"] = categorized.apply(lambda row: " | ".join(_labels_for(row, THEME_CATEGORIES)), axis=1)
    return categorized


def _parse_return_hits(value: Any) -> list[tuple[str, float]]:
    hits: list[tuple[str, float]] = []
    for item in str(value or "").split(" | "):
        if "(" not in item:
            continue
        company, suffix = item.split("(", 1)
        pct_text = suffix.rstrip(")").replace("%", "").replace("+", "").strip()
        pct_value = pd.to_numeric(pct_text, errors="coerce")
        if pd.notna(pct_value):
            hits.append((company.strip(), float(pct_value)))
    return hits


def _with_selected_return_filter(lines: pd.DataFrame, min_return_pct: float, max_laggard_pct: float) -> pd.DataFrame:
    if lines.empty or "price_hot_companies" not in lines.columns:
        return lines.copy()
    filtered = lines.copy()

    def strong_hits(value: Any) -> list[tuple[str, float]]:
        return [(company, pct) for company, pct in _parse_return_hits(value) if pct >= min_return_pct]

    def laggard_hits(value: Any) -> list[tuple[str, float]]:
        return [(company, pct) for company, pct in _parse_return_hits(value) if pct <= max_laggard_pct]

    def opportunity_score(hot_hits: list[tuple[str, float]], slow_hits: list[tuple[str, float]]) -> float:
        if not hot_hits or not slow_hits:
            return 0.0
        return max(pct for _, pct in hot_hits) - min(pct for _, pct in slow_hits)

    strong_series = filtered["price_hot_companies"].apply(strong_hits)
    laggard_series = filtered["price_hot_companies"].apply(laggard_hits)
    filtered["selected_return_hot_companies"] = strong_series.apply(
        lambda hits: " | ".join([f"{company}({pct:+.1f}%)" for company, pct in hits])
    )
    filtered["selected_return_laggard_companies"] = laggard_series.apply(
        lambda hits: " | ".join([f"{company}({pct:+.1f}%)" for company, pct in hits])
    )
    filtered["selected_return_hot_count"] = strong_series.apply(len)
    filtered["selected_return_laggard_count"] = laggard_series.apply(len)
    filtered["selected_opportunity_score"] = [
        round(opportunity_score(hot_hits, slow_hits), 4)
        for hot_hits, slow_hits in zip(strong_series.tolist(), laggard_series.tolist())
    ]
    return filtered[
        (filtered["selected_return_hot_count"] >= 1) & (filtered["selected_return_laggard_count"] >= 1)
    ].copy()


def _filter_lines(lines: pd.DataFrame, query: str, node_count: str, category: str, theme: str) -> pd.DataFrame:
    filtered = lines.copy()
    if query:
        q = query.strip()
        search_cols = [
            col
            for col in [
                "line",
                "company_1",
                "company_2",
                "company_3",
                "company_4",
                "circuit_id",
                "price_hot_companies",
                "custom_categories",
                "theme_categories",
            ]
            if col in filtered.columns
        ]
        mask = pd.Series(False, index=filtered.index)
        for col in search_cols:
            mask = mask | filtered[col].astype(str).str.contains(q, case=False, na=False, regex=False)
        filtered = filtered[mask]
    if node_count in {"3", "4"} and "node_count" in filtered.columns:
        filtered = filtered[filtered["node_count"] == int(node_count)]
    if category and category != "all":
        selected = next((item for item in CUSTOM_CATEGORIES if item["id"] == category), None)
        if selected is not None and "custom_categories" in filtered.columns:
            label = str(selected["label"])
            filtered = filtered[filtered["custom_categories"].astype(str).str.contains(label, regex=False, na=False)]
    if theme and theme != "all":
        selected_theme = next((item for item in THEME_CATEGORIES if item["id"] == theme), None)
        if selected_theme is not None and "theme_categories" in filtered.columns:
            label = str(selected_theme["label"])
            filtered = filtered[filtered["theme_categories"].astype(str).str.contains(label, regex=False, na=False)]
    return filtered


def _company_frequency(lines: pd.DataFrame, limit: int = 20) -> list[dict[str, Any]]:
    if lines.empty:
        return []
    company_cols = [col for col in ["company_1", "company_2", "company_3", "company_4"] if col in lines.columns]
    values: list[str] = []
    for col in company_cols:
        values.extend([str(v).strip() for v in lines[col].dropna().tolist() if str(v).strip()])
    if not values:
        return []
    counts = pd.Series(values).value_counts().head(limit)
    max_count = int(counts.max()) if not counts.empty else 1
    return [
        {"company": company, "count": int(count), "bar_pct": round((int(count) / max_count) * 100.0, 1)}
        for company, count in counts.items()
    ]


def _top_rows(lines: pd.DataFrame, limit: int, min_return_pct: float, max_laggard_pct: float) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in lines.head(limit).to_dict(orient="records"):
        row["total_contract_amount_fmt"] = _fmt_amount(row.get("total_contract_amount"))
        row["max_revenue_ratio_fmt"] = _fmt_percent(row.get("max_revenue_ratio_pct"))
        row["hot_score_fmt"] = _fmt_number(row.get("hot_score"), 2)
        row["price_hot_score_fmt"] = _fmt_number(row.get("price_hot_score"), 2)
        row["category_labels"] = [label for label in str(row.get("custom_categories", "")).split(" | ") if label]
        row["theme_labels"] = [label for label in str(row.get("theme_categories", "")).split(" | ") if label]
        return_map: dict[str, str] = {}
        for item in str(row.get("price_hot_companies", "")).split(" | "):
            if "(" not in item:
                continue
            company, suffix = item.split("(", 1)
            return_map[company.strip()] = suffix.rstrip(")")
        strong_companies = {company for company, pct in _parse_return_hits(row.get("price_hot_companies", "")) if pct >= min_return_pct}
        laggard_companies = {
            company for company, pct in _parse_return_hits(row.get("price_hot_companies", "")) if pct <= max_laggard_pct
        }
        leader = str(row.get("line_return_10d_leader", "")).strip()
        row["line_parts"] = []
        for col in ["company_1", "company_2", "company_3", "company_4"]:
            company = str(row.get(col, "")).strip()
            if not company:
                continue
            row["line_parts"].append(
                {
                    "name": company,
                    "return_label": return_map.get(company, ""),
                    "is_price_hot": company in return_map,
                    "is_strong_hot": company in strong_companies,
                    "is_laggard": company in laggard_companies,
                    "is_leader": company == leader,
                }
            )
        rows.append(row)
    return rows


def _category_counts(lines: pd.DataFrame) -> dict[str, int]:
    counts: dict[str, int] = {}
    if lines.empty or "custom_categories" not in lines.columns:
        return counts
    for value in lines["custom_categories"].fillna("").astype(str):
        for label in [item.strip() for item in value.split(" | ") if item.strip()]:
            counts[label] = counts.get(label, 0) + 1
    return counts


def _theme_counts(lines: pd.DataFrame) -> dict[str, int]:
    counts: dict[str, int] = {}
    if lines.empty or "theme_categories" not in lines.columns:
        return counts
    for value in lines["theme_categories"].fillna("").astype(str):
        for label in [item.strip() for item in value.split(" | ") if item.strip()]:
            counts[label] = counts.get(label, 0) + 1
    return counts


def _build_dashboard_data(
    output_dir: Path,
    query: str,
    node_count: str,
    category: str,
    theme: str,
    min_return_pct: float,
    max_laggard_pct: float,
    limit: int,
) -> dict[str, Any]:
    all_path = output_dir / "supply_chain_lines_all.csv"
    hot_path = output_dir / "supply_chain_lines_hot.csv"
    lines = _read_lines(all_path)
    hot_lines = _read_lines(hot_path)
    source = "all" if not lines.empty else "hot"
    if lines.empty:
        lines = hot_lines
    total_line_count = int(len(lines))
    lines = _with_selected_return_filter(lines, min_return_pct=min_return_pct, max_laggard_pct=max_laggard_pct)
    lines = _with_taxonomies(lines)
    category_counts = _category_counts(lines)
    theme_counts = _theme_counts(lines)

    filtered = _filter_lines(lines, query=query, node_count=node_count, category=category, theme=theme)
    score_col = "selected_opportunity_score" if "selected_opportunity_score" in filtered.columns else "price_hot_score"
    if score_col in filtered.columns:
        filtered["_score_sort"] = pd.to_numeric(filtered[score_col], errors="coerce")
        filtered = filtered.sort_values("_score_sort", ascending=False).drop(columns=["_score_sort"])

    latest_date = "-"
    if not lines.empty and "latest_disclosure_date" in lines.columns:
        dates = pd.to_datetime(lines["latest_disclosure_date"], errors="coerce").dropna()
        if not dates.empty:
            latest_date = str(dates.max().date())

    top_score = float(pd.to_numeric(filtered[score_col], errors="coerce").max()) if not filtered.empty and score_col in filtered.columns else 0.0
    top_line = str(filtered.iloc[0]["line"]) if not filtered.empty and "line" in filtered.columns else "-"
    avg_10d = (
        float(pd.to_numeric(filtered["line_return_10d_avg_pct"], errors="coerce").dropna().mean())
        if not filtered.empty and "line_return_10d_avg_pct" in filtered.columns
        else 0.0
    )
    listed_mean = (
        float(pd.to_numeric(filtered["listed_company_count"], errors="coerce").fillna(0).mean())
        if not filtered.empty and "listed_company_count" in filtered.columns
        else 0.0
    )

    summary = {
        "total_lines": total_line_count,
        "hot_qualified_lines": int(len(lines)),
        "filtered_lines": int(len(filtered)),
        "hot_file_lines": int(len(hot_lines)),
        "top_score": round(top_score, 2),
        "top_line": top_line,
        "avg_10d_return": round(avg_10d, 2),
        "latest_date": latest_date,
        "listed_mean": round(listed_mean, 2),
        "source": source,
        "score_col": score_col,
    }
    return {
        "summary": summary,
        "rows": _top_rows(
            filtered,
            limit,
            min_return_pct=min_return_pct,
            max_laggard_pct=max_laggard_pct,
        ),
        "company_frequency": _company_frequency(filtered.head(1000)),
        "categories": [
            {**category_item, "count": category_counts.get(str(category_item["label"]), 0)}
            for category_item in CUSTOM_CATEGORIES
        ],
        "themes": [
            {**theme_item, "count": theme_counts.get(str(theme_item["label"]), 0)}
            for theme_item in THEME_CATEGORIES
        ],
        "selected_category": category,
        "selected_theme": theme,
        "selected_min_return_pct": min_return_pct,
        "selected_max_laggard_pct": max_laggard_pct,
        "return_threshold_options": [10, 20, 30, 40, 50, 70, 100],
        "laggard_threshold_options": [0, 5, 10, 20, 30, 40],
        "query": query,
        "node_count": node_count,
        "limit": limit,
        "output_dir": str(output_dir),
        "all_path": str(all_path),
        "hot_path": str(hot_path),
    }


def create_app() -> Flask:
    base_dir = _project_root()
    app = Flask(__name__, template_folder=str(base_dir / "templates"))

    @app.get("/")
    def index() -> str:
        output_dir = Path(request.args.get("output_dir") or DEFAULT_OUTPUT_DIR)
        input_csv = Path(request.args.get("input") or DEFAULT_INPUT)
        if not (output_dir / "supply_chain_lines_all.csv").exists() and input_csv.exists():
            write_circuit_outputs(input_csv, output_dir, CircuitConfig(), top_n=300)
        price_csv_raw = request.args.get("price_csv", "")
        price_csv = Path(price_csv_raw) if price_csv_raw else output_dir / "price_returns_10d.csv"
        if price_csv.exists() and (output_dir / "supply_chain_lines_all.csv").exists():
            enrich_output_with_prices(output_dir, load_price_returns(price_csv), top_n=300)

        query = request.args.get("q", "").strip()
        node_count = request.args.get("node_count", "all")
        category = request.args.get("category", "all")
        theme = request.args.get("theme", "all")
        try:
            min_return_pct = float(request.args.get("min_return_pct", "50"))
        except ValueError:
            min_return_pct = 50.0
        try:
            max_laggard_pct = float(request.args.get("max_laggard_pct", "10"))
        except ValueError:
            max_laggard_pct = 10.0
        try:
            limit = int(request.args.get("limit", "100"))
        except ValueError:
            limit = 100
        limit = max(10, min(limit, 500))
        data = _build_dashboard_data(
            output_dir,
            query=query,
            node_count=node_count,
            category=category,
            theme=theme,
            min_return_pct=min_return_pct,
            max_laggard_pct=max_laggard_pct,
            limit=limit,
        )
        data["input_csv"] = str(input_csv)
        data["price_csv"] = str(price_csv)
        return render_template("dashboard.html", **data)

    @app.post("/refresh")
    def refresh() -> Response:
        input_csv = Path(request.form.get("input") or DEFAULT_INPUT)
        output_dir = Path(request.form.get("output_dir") or DEFAULT_OUTPUT_DIR)
        hot_companies = _parse_hot_companies(request.form.get("hot_companies", ""))
        _, _, lines = write_circuit_outputs(
            input_csv=input_csv,
            output_dir=output_dir,
            config=CircuitConfig(),
            hot_companies=hot_companies,
            top_n=300,
        )
        price_csv_raw = request.form.get("price_csv", "").strip()
        if price_csv_raw and Path(price_csv_raw).exists():
            price_returns = load_price_returns(Path(price_csv_raw))
            enrich_output_with_prices(output_dir, price_returns, top_n=300)
        elif request.form.get("fetch_prices") == "1":
            price_returns = fetch_price_returns(extract_line_companies(lines, max_companies=1000))
            price_path = output_dir / "price_returns_10d.csv"
            price_returns.to_csv(price_path, index=False, encoding="utf-8-sig")
            enrich_output_with_prices(output_dir, price_returns, top_n=300)
        return redirect(
            url_for(
                "index",
                input=str(input_csv),
                output_dir=str(output_dir),
                price_csv=price_csv_raw,
                q=request.form.get("q", ""),
                node_count=request.form.get("node_count", "all"),
                category=request.form.get("category", "all"),
                theme=request.form.get("theme", "all"),
                min_return_pct=request.form.get("min_return_pct", "50"),
                max_laggard_pct=request.form.get("max_laggard_pct", "10"),
            )
        )

    @app.get("/download/<kind>")
    def download(kind: str) -> Any:
        output_dir = Path(request.args.get("output_dir") or DEFAULT_OUTPUT_DIR)
        filename = "supply_chain_lines_hot.csv" if kind == "hot" else "supply_chain_lines_all.csv"
        path = output_dir / filename
        if not path.exists():
            return Response("File not found", status=404, mimetype="text/plain")
        return send_file(path, as_attachment=True, download_name=filename)

    return app


def main() -> None:
    app = create_app()
    host = os.environ.get("SUPPLY_CHAIN_DASHBOARD_HOST", "127.0.0.1")
    port_raw = os.environ.get("SUPPLY_CHAIN_DASHBOARD_PORT", "8502")
    try:
        port = int(port_raw)
    except ValueError:
        port = 8502
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    main()
