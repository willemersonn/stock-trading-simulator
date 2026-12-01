"""
market_data.py - Loads the starting market from CSV files and runs a random
market simulation so there's plenty of trade data to analyze.
"""

import csv
import os
import random

from models import (Exchange, Stock, RetailTrader, InstitutionalTrader, TradingError)

TRADER_CLASSES = {"Retail": RetailTrader, "Institutional": InstitutionalTrader}


def load_exchange(data_dir="data"):
    """Build an Exchange from stocks.csv, traders.csv, and holdings.csv."""
    exchange = Exchange("Canes Stock Exchange")

    with open(os.path.join(data_dir, "stocks.csv"), newline="") as f:
        for row in csv.DictReader(f):
            exchange.list_stock(Stock(row["ticker"], row["name"], row["sector"], float(row["price"])))

    with open(os.path.join(data_dir, "traders.csv"), newline="") as f:
        for row in csv.DictReader(f):
            trader_class = TRADER_CLASSES.get(row["type"])
            if trader_class is None:
                print(f"Skipping {row['trader_id']}: unknown trader type '{row['type']}'.")
                continue
            exchange.add_trader(trader_class(row["trader_id"], row["name"], float(row["cash"])))

    with open(os.path.join(data_dir, "holdings.csv"), newline="") as f:
        for row in csv.DictReader(f):
            trader = exchange.get_trader(row["trader_id"])
            trader.holdings[row["ticker"]] = int(row["shares"])

    exchange.record_starting_values()
    return exchange


def seed_liquidity(exchange, market_maker_id="MM1", levels=5, size=100):
    """
    The market maker posts buy and sell orders at several prices around each
    stock's current price, so there's always someone to trade with.
    """
    for ticker, stock in exchange.stocks.items():
        for level in range(1, levels + 1):
            gap = 0.002 * level          # 0.2%, 0.4%, ... away from the price
            try:
                exchange.place_order(market_maker_id, ticker, "SELL", size, stock.last_price * (1 + gap))
                exchange.place_order(market_maker_id, ticker, "BUY", size, stock.last_price * (1 - gap))
            except TradingError:
                pass                     # e.g. ran out of shares/cash - just skip that level


def simulate(exchange, rounds=500, seed=None, verbose=False):
    """
    Generate random orders from every non-market-maker trader.
    Returns (number of orders accepted, number rejected).
    """
    rng = random.Random(seed)            # pass a seed to get the same results every run
    trader_ids = [t for t in exchange.traders if t != "MM1"]
    tickers = list(exchange.stocks)
    accepted = rejected = 0

    for i in range(rounds):
        trader_id = rng.choice(trader_ids)
        ticker = rng.choice(tickers)
        trader = exchange.traders[trader_id]
        stock = exchange.stocks[ticker]

        # Traders lean toward selling what they own and buying what they don't.
        side = "SELL" if trader.shares_of(ticker) > 0 and rng.random() < 0.5 else "BUY"
        max_qty = 200 if trader.trader_type == "Institutional" else 20
        quantity = rng.randint(1, max_qty)

        if rng.random() < 0.2:
            price = None                 # 20% market orders
        else:
            price = round(stock.last_price * rng.uniform(0.985, 1.015), 2)

        # Most traders size orders to what they can afford/own, but ~5% of the
        # time they "fat-finger" a bad order so the error handling gets exercised.
        if rng.random() > 0.05:
            if side == "BUY":
                quantity = min(quantity, int(trader.available_cash() // (stock.last_price * 1.02)))
            else:
                quantity = min(quantity, trader.available_shares(ticker))
            if quantity < 1:
                continue                 # can't afford / nothing to sell - skip this turn

        try:
            exchange.place_order(trader_id, ticker, side, quantity, price)
            accepted += 1
        except TradingError as err:
            rejected += 1
            if verbose:
                print(f"  rejected: {err}")

        # Every 50 rounds the market maker refreshes its quotes around the new prices.
        if (i + 1) % 50 == 0:
            refresh_market_maker(exchange)

    return accepted, rejected


def refresh_market_maker(exchange, market_maker_id="MM1"):
    """Cancel the market maker's old quotes and post fresh ones."""
    mm = exchange.get_trader(market_maker_id)
    for order in list(mm.open_orders):   # copy the list because cancel_order changes it
        exchange.cancel_order(market_maker_id, order.order_id)
    seed_liquidity(exchange, market_maker_id)
