# Stock Trading Simulator

A simulated stock exchange built in Python. Traders place buy and sell orders, an order-matching
engine pairs buyers with sellers, prices move with every trade, and a Pandas report analyzes the
session at the end.

Built for our Python class pair-programming capstone by **[Your Name]** and **[Partner's Name]**.

## Features
- **10 listed stocks** across 5 sectors, loaded from CSV files
- **Two trader types** (Retail and Institutional) with different commission rates
- **Limit and market orders**, matched by price-time priority (the best price goes first; at equal prices, the earliest order goes first)
- **Recursive matching engine**: one order can fill against several waiting orders
- **Order book view** showing bids, asks, and the spread
- **Error handling** for bad inputs, unknown tickers or traders, insufficient cash or shares, and invalid orders
- **Random market simulation** to generate realistic trading activity
- **Pandas analysis report**: price movement, volume by ticker and sector, VWAP, trader P&L leaderboard, fill rates, and rejected-order breakdown, all exported to CSV

## How to run
```bash
pip install pandas
python main.py
```
In Google Colab:
```
!git clone https://github.com/<your-username>/stock-trading-simulator.git
%cd stock-trading-simulator
!python main.py
```
Tip: choose option **7** (simulate ~500 orders), then option **8** to see the full report.

## Project structure
| File | What it does |
|---|---|
| `models.py` | All classes: `Stock`, `Trader` (+ `RetailTrader`, `InstitutionalTrader`), `Order` (+ `LimitOrder`, `MarketOrder`), `OrderBook`, `Exchange`, and the custom exceptions |
| `market_data.py` | Loads the starting market from CSV files, seeds market-maker liquidity, and runs the random simulation |
| `analysis.py` | Converts exchange records into DataFrames and builds the report |
| `main.py` | Text menu and input validation |
| `data/` | `stocks.csv`, `traders.csv`, `holdings.csv`: starting market data |

## Course concepts used
| Concept | Where |
|---|---|
| Lists | `OrderBook.bids` / `asks`, `Stock.price_history`, `Exchange.trades` |
| Dictionaries | `Exchange.stocks`, `traders`, `books`, `Trader.holdings`, the menu `actions` dict |
| Sets | `Exchange.sectors` (unique sectors) |
| Tuples | Each trade and rejection is stored as a fixed tuple record |
| Classes & inheritance | `RetailTrader` / `InstitutionalTrader` inherit from `Trader`; `LimitOrder` / `MarketOrder` inherit from `Order` |
| Polymorphism | Each order type implements its own `can_match()` |
| Class variables | `Order._next_id` gives every order a unique ID |
| Recursion | `Exchange._match()` calls itself until the order is filled or no match is possible |
| Exceptions | Custom `TradingError` hierarchy; `try/except` in every input helper |
| File I/O | `csv.DictReader` to load data; Pandas `to_csv` to export reports |
| Pandas | `groupby`/`agg`, `merge`, `sort_values`, `value_counts`, calculated columns |
