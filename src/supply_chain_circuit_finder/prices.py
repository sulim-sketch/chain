"""Price return integration for supply-chain lines."""

from __future__ import annotations

import os
from functools import lru_cache
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from supply_chain_circuit_finder.identifiers import add_circuit_ids


RETURN_WINDOW_SESSIONS = 10
HOT_RETURN_THRESHOLD = 0.50


COMPANY_ALIASES = {
    "POSCO홀딩스": "포스코홀딩스",
    "HD현대중공업": "현대중공업",
}

YFINANCE_TICKERS = {
    "테슬라": "TSLA",
    "Tesla": "TSLA",
    "NVIDIA": "NVDA",
    "엔비디아": "NVDA",
    "Micron": "MU",
    "마이크론": "MU",
    "TSMC": "TSM",
    "Apple": "AAPL",
    "애플": "AAPL",
    "Microsoft": "MSFT",
    "마이크로소프트": "MSFT",
}


def _clean_company(value: Any) -> str:
    return str(value).strip()


def extract_line_companies(lines: pd.DataFrame, max_companies: int | None = None) -> list[str]:
    company_cols = [col for col in ["company_1", "company_2", "company_3", "company_4"] if col in lines.columns]
    companies: list[str] = []
    for col in company_cols:
        for value in lines[col].dropna().tolist():
            company = _clean_company(value)
            if company:
                companies.append(company)
    if not companies:
        return []
    counts = pd.Series(companies).value_counts()
    if max_companies is not None:
        counts = counts.head(max_companies)
    selected = set(counts.index.astype(str).tolist())
    selected.update(set(YFINANCE_TICKERS))
    return sorted(selected)


def load_price_returns(price_csv: Path) -> pd.DataFrame:
    """Load either a returns file or a close-price time-series CSV."""
    frame = pd.read_csv(price_csv, low_memory=False)
    columns = set(frame.columns)
    if {"company", "return_10d"}.issubset(columns):
        out = frame.copy()
        out["return_10d"] = pd.to_numeric(out["return_10d"], errors="coerce")
        return out.dropna(subset=["company", "return_10d"])
    if {"company", "return_10d_pct"}.issubset(columns):
        out = frame.copy()
        out["return_10d"] = pd.to_numeric(out["return_10d_pct"], errors="coerce") / 100.0
        return out.dropna(subset=["company", "return_10d"])
    if "date" not in frame.columns:
        raise ValueError("price CSV must contain either company/return_10d or date + close columns")

    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date"]).sort_values("date")
    rows: list[dict[str, Any]] = []
    for col in frame.columns:
        if col == "date":
            continue
        series = pd.to_numeric(frame[col], errors="coerce").dropna()
        if len(series) < RETURN_WINDOW_SESSIONS + 1:
            continue
        start = float(series.iloc[-(RETURN_WINDOW_SESSIONS + 1)])
        end = float(series.iloc[-1])
        if abs(start) < 1e-12:
            continue
        rows.append({"company": col, "ticker": col, "market": "CSV", "return_10d": (end / start) - 1.0})
    return pd.DataFrame(rows)


@lru_cache(maxsize=1)
def _krx_name_to_ticker() -> dict[str, str]:
    mapping: dict[str, str] = {}
    try:
        from pykrx import stock

        if os.environ.get("KRX_ID") and os.environ.get("KRX_PW"):
            today = date.today().strftime("%Y%m%d")
            for market in ["KOSPI", "KOSDAQ", "KONEX"]:
                for ticker in stock.get_market_ticker_list(today, market=market):
                    name = stock.get_market_ticker_name(ticker)
                    if name:
                        mapping[name.strip()] = ticker
    except Exception:
        mapping = {}
    if mapping:
        return mapping
    try:
        import FinanceDataReader as fdr

        listing = fdr.StockListing("KRX")
        if {"Name", "Code"}.issubset(listing.columns):
            for _, row in listing.dropna(subset=["Name", "Code"]).iterrows():
                mapping[str(row["Name"]).strip()] = str(row["Code"]).zfill(6)
    except Exception:
        return {}
    return mapping


def _window_return_from_closes(closes: pd.Series) -> float | None:
    series = pd.to_numeric(closes, errors="coerce").dropna()
    if len(series) < RETURN_WINDOW_SESSIONS + 1:
        return None
    start = float(series.iloc[-(RETURN_WINDOW_SESSIONS + 1)])
    end = float(series.iloc[-1])
    if abs(start) < 1e-12:
        return None
    return (end / start) - 1.0


def _fetch_krx_return(company: str, ticker: str, lookback_days: int) -> dict[str, Any] | None:
    from pykrx import stock

    end = date.today()
    start = end - timedelta(days=lookback_days)
    ohlcv = stock.get_market_ohlcv_by_date(start.strftime("%Y%m%d"), end.strftime("%Y%m%d"), ticker)
    if ohlcv.empty or "종가" not in ohlcv.columns:
        return None
    ret = _window_return_from_closes(ohlcv["종가"])
    if ret is None:
        return None
    return {
        "company": company,
        "ticker": ticker,
        "market": "KRX",
        "return_10d": ret,
        "last_price": float(pd.to_numeric(ohlcv["종가"], errors="coerce").dropna().iloc[-1]),
        "as_of": str(pd.to_datetime(ohlcv.index[-1]).date()),
    }


def _fetch_krx_returns_bulk(companies: list[str], lookback_days: int) -> tuple[list[dict[str, Any]], set[str]]:
    if not (os.environ.get("KRX_ID") and os.environ.get("KRX_PW")):
        return _fetch_fdr_returns_bulk(companies, lookback_days)
    try:
        from pykrx import stock
    except Exception:
        return _fetch_fdr_returns_bulk(companies, lookback_days)

    krx_map = _krx_name_to_ticker()
    ticker_to_company: dict[str, str] = {}
    mapped_companies: set[str] = set()
    for company in companies:
        lookup_name = COMPANY_ALIASES.get(company, company)
        ticker = krx_map.get(lookup_name)
        if ticker:
            ticker_to_company[ticker] = company
            mapped_companies.add(company)

    if not ticker_to_company:
        return [], mapped_companies

    closes_by_ticker: dict[str, list[tuple[pd.Timestamp, float]]] = {ticker: [] for ticker in ticker_to_company}
    end = pd.Timestamp(date.today())
    start = end - pd.Timedelta(days=lookback_days)
    for dt in pd.bdate_range(start=start, end=end):
        ymd = dt.strftime("%Y%m%d")
        for market in ["KOSPI", "KOSDAQ", "KONEX"]:
            try:
                ohlcv = stock.get_market_ohlcv_by_ticker(ymd, market=market)
            except Exception:
                continue
            if ohlcv.empty or "종가" not in ohlcv.columns:
                continue
            for ticker in set(ohlcv.index.astype(str)).intersection(ticker_to_company):
                close = pd.to_numeric(ohlcv.loc[ticker, "종가"], errors="coerce")
                if pd.notna(close) and float(close) > 0:
                    closes_by_ticker[ticker].append((dt, float(close)))

    rows: list[dict[str, Any]] = []
    for ticker, observations in closes_by_ticker.items():
        observations = sorted(observations, key=lambda item: item[0])
        if len(observations) < RETURN_WINDOW_SESSIONS + 1:
            continue
        start_close = observations[-(RETURN_WINDOW_SESSIONS + 1)][1]
        end_close = observations[-1][1]
        if abs(start_close) < 1e-12:
            continue
        company = ticker_to_company[ticker]
        rows.append(
            {
                "company": company,
                "ticker": ticker,
                "market": "KRX",
                "return_10d": (end_close / start_close) - 1.0,
                "last_price": end_close,
                "as_of": str(observations[-1][0].date()),
            }
        )
    if rows:
        return rows, mapped_companies
    return _fetch_fdr_returns_bulk(companies, lookback_days)


def _fetch_fdr_returns_bulk(companies: list[str], lookback_days: int) -> tuple[list[dict[str, Any]], set[str]]:
    try:
        import FinanceDataReader as fdr
    except Exception:
        return [], set()

    krx_map = _krx_name_to_ticker()
    rows: list[dict[str, Any]] = []
    mapped_companies: set[str] = set()
    end = date.today()
    start = end - timedelta(days=lookback_days)
    for company in companies:
        lookup_name = COMPANY_ALIASES.get(company, company)
        ticker = krx_map.get(lookup_name)
        if not ticker:
            continue
        mapped_companies.add(company)
        try:
            frame = fdr.DataReader(ticker, start, end)
        except Exception:
            continue
        if frame.empty or "Close" not in frame.columns:
            continue
        ret = _window_return_from_closes(frame["Close"])
        if ret is None:
            continue
        close_series = pd.to_numeric(frame["Close"], errors="coerce").dropna()
        rows.append(
            {
                "company": company,
                "ticker": ticker,
                "market": "KRX-FDR",
                "return_10d": ret,
                "last_price": float(close_series.iloc[-1]),
                "as_of": str(pd.to_datetime(close_series.index[-1]).date()),
            }
        )
    return rows, mapped_companies


def _fetch_yfinance_return(company: str, ticker: str, lookback_days: int) -> dict[str, Any] | None:
    import yfinance as yf

    hist = yf.download(ticker, period=f"{lookback_days}d", interval="1d", progress=False, auto_adjust=False)
    if hist.empty:
        return None
    close_col = "Adj Close" if "Adj Close" in hist.columns else "Close"
    closes = hist[close_col]
    if isinstance(closes, pd.DataFrame):
        closes = closes.iloc[:, 0]
    ret = _window_return_from_closes(closes)
    if ret is None:
        return None
    close_series = pd.to_numeric(closes, errors="coerce").dropna()
    return {
        "company": company,
        "ticker": ticker,
        "market": "YF",
        "return_10d": ret,
        "last_price": float(close_series.iloc[-1]),
        "as_of": str(pd.to_datetime(close_series.index[-1]).date()),
    }


def fetch_price_returns(companies: list[str], lookback_days: int = 30) -> pd.DataFrame:
    """Fetch 10-trading-day returns for companies that can be mapped to tickers."""
    rows, krx_mapped_companies = _fetch_krx_returns_bulk(companies, lookback_days)
    for company in companies:
        if company in krx_mapped_companies:
            continue
        yf_ticker = YFINANCE_TICKERS.get(company)
        if yf_ticker:
            row = _fetch_yfinance_return(company, yf_ticker, lookback_days)
            if row:
                rows.append(row)
    result = pd.DataFrame(rows)
    if not result.empty:
        result["return_10d"] = pd.to_numeric(result["return_10d"], errors="coerce")
        # Ten-session returns outside this band are usually split/name-change or vendor artifacts.
        result = result[result["return_10d"].between(-0.8, 3.0)]
        result["return_10d_pct"] = result["return_10d"] * 100.0
        result = result.sort_values("return_10d", ascending=False).reset_index(drop=True)
    return result


def apply_price_hotness(lines: pd.DataFrame, returns: pd.DataFrame) -> pd.DataFrame:
    if lines.empty or returns.empty:
        return lines
    ret_map = {
        str(row["company"]).strip(): float(row["return_10d"])
        for _, row in returns.dropna(subset=["company", "return_10d"]).iterrows()
    }
    ticker_map = {
        str(row["company"]).strip(): str(row.get("ticker", ""))
        for _, row in returns.dropna(subset=["company", "return_10d"]).iterrows()
    }
    rows: list[dict[str, Any]] = []
    for row in lines.to_dict(orient="records"):
        companies = [_clean_company(row.get(col, "")) for col in ["company_1", "company_2", "company_3", "company_4"]]
        companies = [company for company in companies if company]
        hits = [(company, ret_map[company]) for company in companies if company in ret_map]
        if hits:
            returns_only = [ret for _, ret in hits]
            avg_ret = sum(returns_only) / len(returns_only)
            max_company, max_ret = max(hits, key=lambda item: item[1])
            hot_companies = " | ".join([f"{company}({ret * 100.0:+.1f}%)" for company, ret in hits])
            tickers = " | ".join([ticker_map.get(company, "") for company, _ in hits if ticker_map.get(company, "")])
        else:
            avg_ret = float("nan")
            max_ret = float("nan")
            max_company = ""
            hot_companies = ""
            tickers = ""
        row["price_company_count"] = len(hits)
        strong_hits = [(company, ret) for company, ret in hits if ret >= HOT_RETURN_THRESHOLD]
        row["line_return_10d_avg_pct"] = round(avg_ret * 100.0, 4) if hits else ""
        row["line_return_10d_max_pct"] = round(max_ret * 100.0, 4) if hits else ""
        row["line_return_10d_leader"] = max_company
        row["price_hot_companies"] = hot_companies
        row["price_hot_strong_companies"] = " | ".join([f"{company}({ret * 100.0:+.1f}%)" for company, ret in strong_hits])
        row["price_hot_strong_count"] = len(strong_hits)
        row["price_hot_qualifies"] = len(strong_hits) >= 2
        row["price_tickers"] = tickers
        row["price_hot_score"] = round(avg_ret * 100.0, 4) if hits else ""
        rows.append(row)

    out = pd.DataFrame(rows)
    out["_price_sort"] = pd.to_numeric(out["price_hot_score"], errors="coerce")
    out = out.sort_values(
        ["price_hot_qualifies", "price_hot_strong_count", "_price_sort", "line_return_10d_max_pct", "total_contract_amount"],
        ascending=[False, False, False, False, False],
    ).drop(columns=["_price_sort"])
    out = out.reset_index(drop=True)
    if "price_hot_rank" in out.columns:
        out = out.drop(columns=["price_hot_rank"])
    out.insert(0, "price_hot_rank", out.index + 1)
    return out


def _company_code_map_from_returns(price_returns: pd.DataFrame) -> dict[str, str]:
    if price_returns.empty or not {"company", "ticker"}.issubset(price_returns.columns):
        return {}
    return {
        str(row["company"]).strip(): str(row["ticker"]).strip()
        for _, row in price_returns.dropna(subset=["company", "ticker"]).iterrows()
        if str(row["company"]).strip() and str(row["ticker"]).strip()
    }


def enrich_output_with_prices(
    output_dir: Path,
    price_returns: pd.DataFrame,
    top_n: int = 300,
) -> tuple[Path, Path, pd.DataFrame]:
    all_path = output_dir / "supply_chain_lines_all.csv"
    hot_path = output_dir / "supply_chain_lines_hot.csv"
    lines = pd.read_csv(all_path, low_memory=False, on_bad_lines="skip")
    if "line" in lines.columns:
        lines = lines[lines["line"].astype(str).str.contains("->", na=False)]
    enriched = apply_price_hotness(lines, price_returns)
    company_code_map = _company_code_map_from_returns(price_returns)
    company_code_map.update(_krx_name_to_ticker())
    enriched = add_circuit_ids(enriched, company_code_map=company_code_map)
    all_tmp_path = all_path.with_suffix(".tmp.csv")
    hot_tmp_path = hot_path.with_suffix(".tmp.csv")
    enriched.to_csv(all_tmp_path, index=False, encoding="utf-8-sig")
    all_tmp_path.replace(all_path)
    if "price_hot_qualifies" in enriched.columns:
        qualifies = enriched["price_hot_qualifies"].astype(str).str.lower().isin({"true", "1", "yes"})
        hot_lines = enriched[qualifies].head(top_n)
    else:
        hot_lines = enriched.head(0)
    hot_lines.to_csv(hot_tmp_path, index=False, encoding="utf-8-sig")
    hot_tmp_path.replace(hot_path)
    return all_path, hot_path, enriched
