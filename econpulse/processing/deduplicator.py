from __future__ import annotations

import hashlib

import pandas as pd


def deduplicate_news(
    news: pd.DataFrame,
    metadata: pd.DataFrame,
    symbols: list[str],
) -> pd.DataFrame:
    if news.empty:
        return news.assign(symbol=pd.Series(dtype="string"), sector=pd.Series(dtype="string"), industry=pd.Series(dtype="string"))

    result = news.copy()
    lookup = metadata.set_index("symbol").to_dict("index")
    symbol_to_name = {row["symbol"]: row["name"] for row in metadata.to_dict("records")}

    associated_symbols = []
    sectors = []
    industries = []
    for _, row in result.iterrows():
        haystack = " ".join(
            clean for clean in (row.get("title"), row.get("description")) if isinstance(clean, str)
        ).lower()
        query = str(row.get("query") or "").lower()
        matched = []
        for symbol in symbols:
            name = str(symbol_to_name.get(symbol, symbol)).lower()
            if symbol.lower() in haystack or name in haystack or symbol.lower() == query or name == query:
                matched.append(symbol)
        associated_symbols.append(",".join(matched) if matched else None)
        matched_metadata = [lookup[symbol] for symbol in matched if symbol in lookup]
        sectors.append(",".join(dict.fromkeys(x["sector"] for x in matched_metadata if x.get("sector"))) or None)
        industries.append(",".join(dict.fromkeys(x["industry"] for x in matched_metadata if x.get("industry"))) or None)
    result["symbol"] = associated_symbols
    result["sector"] = sectors
    result["industry"] = industries
    result["market"] = None
    result["data_quality"] = result["invalid_fields"].map(
        lambda value: "invalid" if value else "valid"
    ) if "invalid_fields" in result else "valid"
    result["fingerprint"] = (
        result["title"].fillna("").str.strip().str.lower().str.replace(r"\s+", " ", regex=True)
        + "|"
        + result["published_at"].astype("string")
    ).map(lambda value: hashlib.sha256(value.encode("utf-8")).hexdigest())
    return result.drop_duplicates(subset=["fingerprint"])
