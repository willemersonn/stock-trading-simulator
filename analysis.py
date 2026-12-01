"""
analysis.py - Turns the exchange's records into Pandas DataFrames and builds
the end-of-session analytical report.
"""

import os
import pandas as pd

from models import Exchange


# ---------------------------------------------------------------------------
# Converting objects -> DataFrames
# ---------------------------------------------------------------------------
def trades_df(exchange):
    df = pd.DataFrame(exchange.trades, columns=Exchange.TRADE_COLUMNS)
    df["value"] = df["quantity"] * df["price"]
    return df


def stocks_df(exchange):
    rows = [{"ticker": s.ticker, "name": s.name, "sector": s.sector,
             "open_price": s.price_history[0], "last_price": s.last_price,
             "high": max(s.price_history), "low": min(s.price_history)}
            for s in exchange.stocks.values()]
    df = pd.DataFrame(rows)
    df["pct_change"] = (df["last_price"] / df["open_price"] - 1) * 100
    return df


def orders_df(exchange):
    rows = [{"order_id": o.order_id, "trader_id": o.trader.trader_id,
             "trader_type": o.trader.trader_type, "ticker": o.ticker,
             "side": o.side, "order_type": o.order_type, "quantity": o.quantity,
             "filled": o.filled_quantity(), "status": o.status}
            for o in exchange.orders.values()]
    return pd.DataFrame(rows)


def traders_df(exchange):
    rows = []
    for t in exchange.traders.values():
        current = t.portfolio_value(exchange.stocks)
        rows.append({"trader_id": t.trader_id, "name": t.name, "type": t.trader_type,
                     "cash": t.cash, "starting_value": t.starting_value,
                     "current_value": current, "pnl": current - t.starting_value,
                     "num_positions": len(t.holdings)})
    df = pd.DataFrame(rows)
    df["return_pct"] = df["pnl"] / df["starting_value"] * 100
    return df


def rejections_df(exchange):
    return pd.DataFrame(exchange.rejections,
                        columns=["step", "trader_id", "ticker", "side", "reason"])


# ---------------------------------------------------------------------------
# Analysis tables
# ---------------------------------------------------------------------------
def volume_by_ticker(trades):
    summary = trades.groupby("ticker").agg(
        num_trades=("trade_id", "count"),
        shares_traded=("quantity", "sum"),
        dollar_volume=("value", "sum"))
    # VWAP = volume-weighted average price = total $ traded / total shares traded
    summary["vwap"] = summary["dollar_volume"] / summary["shares_traded"]
    return summary.sort_values("dollar_volume", ascending=False)


def volume_by_sector(trades, stocks):
    merged = trades.merge(stocks[["ticker", "sector"]], on="ticker")
    summary = merged.groupby("sector").agg(
        num_trades=("trade_id", "count"), dollar_volume=("value", "sum"))
    summary["share_of_volume_pct"] = summary["dollar_volume"] / summary["dollar_volume"].sum() * 100
    return summary.sort_values("dollar_volume", ascending=False)


def trader_leaderboard(traders):
    cols = ["trader_id", "name", "type", "starting_value", "current_value", "pnl", "return_pct"]
    return traders[cols].sort_values("return_pct", ascending=False).reset_index(drop=True)


def fill_rates(orders):
    """What % of ordered shares actually got filled, by order type and side."""
    summary = orders.groupby(["order_type", "side"]).agg(
        orders=("order_id", "count"), shares_ordered=("quantity", "sum"),
        shares_filled=("filled", "sum"))
    summary["fill_rate_pct"] = summary["shares_filled"] / summary["shares_ordered"] * 100
    return summary


def most_active_traders(trades, top_n=5):
    """Count each trader on both the buy side and the sell side."""
    buys = trades.groupby("buyer_id")["value"].sum()
    sells = trades.groupby("seller_id")["value"].sum()
    activity = pd.DataFrame({"bought": buys, "sold": sells}).fillna(0)
    activity["total"] = activity["bought"] + activity["sold"]
    return activity.sort_values("total", ascending=False).head(top_n)


# ---------------------------------------------------------------------------
# Full report
# ---------------------------------------------------------------------------
def generate_report(exchange, export_dir="reports"):
    trades = trades_df(exchange)
    if trades.empty:
        print("No trades yet - place some orders or run the simulation first.")
        return

    stocks = stocks_df(exchange)
    orders = orders_df(exchange)
    traders = traders_df(exchange)
    rejections = rejections_df(exchange)

    pd.set_option("display.float_format", "{:,.2f}".format)
    pd.set_option("display.width", 140)
    pd.set_option("display.max_columns", None)

    sections = {
        "Price movement": stocks.set_index("ticker")[["open_price", "last_price", "high", "low", "pct_change"]]
                                .sort_values("pct_change", ascending=False),
        "Volume by ticker": volume_by_ticker(trades),
        "Volume by sector": volume_by_sector(trades, stocks),
        "Trader leaderboard (by return %)": trader_leaderboard(traders),
        "Most active traders ($ traded)": most_active_traders(trades),
        "Fill rates": fill_rates(orders),
        "Rejected orders by reason": rejections["reason"].value_counts().to_frame("count"),
    }

    print(f"\n=========== {exchange.name} - Session Report ===========")
    print(f"Trades: {len(trades):,} | Shares: {trades['quantity'].sum():,} | "
          f"Dollar volume: ${trades['value'].sum():,.2f} | Rejected orders: {len(rejections):,}")
    for title, table in sections.items():
        print(f"\n--- {title} ---")
        print(table)

    os.makedirs(export_dir, exist_ok=True)
    trades.to_csv(os.path.join(export_dir, "trades.csv"), index=False)
    orders.to_csv(os.path.join(export_dir, "orders.csv"), index=False)
    trader_leaderboard(traders).to_csv(os.path.join(export_dir, "leaderboard.csv"), index=False)
    volume_by_ticker(trades).to_csv(os.path.join(export_dir, "volume_by_ticker.csv"))
    print(f"\nCSV files saved to the '{export_dir}/' folder.")
