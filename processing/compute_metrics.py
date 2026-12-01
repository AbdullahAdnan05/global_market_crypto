import pandas as pd
from sqlalchemy import text
from database.db_engine import get_engine
from datetime import datetime, timedelta

def compute_historical_metrics(granularity="hourly") -> pd.DataFrame:
    engine = get_engine()
    with engine.connect() as conn:
        query = text("""
            SELECT coin_id, symbol, price, timestamp
            FROM crypto_prices
            WHERE granularity = :granularity
            ORDER BY coin_id, timestamp ASC
        """)
        df = pd.read_sql(query, conn, params={"granularity": granularity})

    if df.empty:
        print("No historical data found for metrics")
        return pd.DataFrame()

    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["price"] = pd.to_numeric(df["price"], errors="coerce")

    all_metrics = []

    for coin_id, group in df.groupby("coin_id"):
        # Sort and remove duplicate timestamps so time-based rolling works cleanly
        group = group.sort_values("timestamp").drop_duplicates(subset=["timestamp"]).copy()
        symbol = group["symbol"].iloc[0]

        # Set timestamp as index to use time-based rolling windows ('7D' and '24h')
        indexed = group.set_index("timestamp")

        rolling_mean_7d = indexed["price"].rolling("7D", min_periods=1).mean()
        volatility_24h = indexed["price"].rolling("24h", min_periods=2).std().fillna(0)
        cv_24h_pct = (volatility_24h / rolling_mean_7d * 100).fillna(0)

        coin_metrics = pd.DataFrame({
            "coin_id": coin_id,
            "symbol": symbol,
            "rolling_mean_7d": rolling_mean_7d.round(4).values,
            "volatility_24h": volatility_24h.round(4).values,
            "cv_24h_pct": cv_24h_pct.round(2).values,
            "computed_at": indexed.index,  # Uses each historical point's timestamp
            "granularity": granularity
        })
        all_metrics.append(coin_metrics)

    return pd.concat(all_metrics, ignore_index=True)


def compute_metrics(granularity="hourly") -> pd.DataFrame:
    engine = get_engine()
    with engine.connect() as conn:
        query= text("""
            SELECT coin_id, symbol, price, timestamp
            FROM crypto_prices
            WHERE granularity = :granularity
                AND timestamp >= :since            
        """)
        since = datetime.utcnow() - timedelta(days=7)
        df = pd.read_sql(query, conn, params={"granularity": granularity, "since": since})
        
    if df.empty:
        print("NO data found for metrics")
        return pd.DataFrame()
    
    metrics = []
    
    for coin_id, group in df.groupby("coin_id"):
        symbol = group["symbol"].iloc[0]
        
        # # Before we was counting 
        # rolling_mean = group["price"].rolling(window=24, min_periods=1).mean().iloc[-1]
        # volatility = group["price"].tail(24).std()
        
        # ⏱ Filter by time instead of row count
        last_24h = group[group["timestamp"] >= datetime.utcnow() - timedelta(hours=24)]
        last_7d  = group[group["timestamp"] >= datetime.utcnow() - timedelta(days=7)]

        rolling_mean = last_7d["price"].mean()
        volatility = last_24h["price"].std()
        cv = (volatility / rolling_mean * 100 ) if rolling_mean else 0  # coefficient of variation

        metrics.append({
            "coin_id": coin_id,
            "symbol": symbol,
            "rolling_mean_7d": round(rolling_mean, 4),
            "volatility_24h": round(volatility, 4),
            "cv_24h_pct": round(cv, 2),
            "computed_at": datetime.utcnow(),
            "granularity": granularity
        })
    return pd.DataFrame(metrics)