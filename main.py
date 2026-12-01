"""
main.py - Text menu for the Stock Trading Simulator.
Run with:  python main.py
"""

from models import TradingError
from market_data import load_exchange, seed_liquidity, simulate
from analysis import generate_report


# ---------------------------------------------------------------------------
# Input helpers - keep asking until the user types something valid
# ---------------------------------------------------------------------------
def get_int(prompt, minimum=None):
    while True:
        try:
            value = int(input(prompt))
            if minimum is not None and value < minimum:
                print(f"  Please enter a number >= {minimum}.")
                continue
            return value
        except ValueError:
            print("  That's not a whole number - try again.")


def get_float(prompt, allow_blank=False):
    while True:
        text = input(prompt).strip()
        if allow_blank and text == "":
            return None
        try:
            value = float(text)
            if value <= 0:
                print("  Please enter a positive number.")
                continue
            return value
        except ValueError:
            print("  That's not a valid number - try again.")


def get_choice(prompt, options):
    options = [o.upper() for o in options]
    while True:
        text = input(prompt).strip().upper()
        if text in options:
            return text
        print(f"  Please choose one of: {', '.join(options)}")


# ---------------------------------------------------------------------------
# Menu actions
# ---------------------------------------------------------------------------
def show_stocks(exchange):
    print(f"\n{'TICKER':<6} {'NAME':<24} {'SECTOR':<14} {'PRICE':>10}")
    for stock in exchange.stocks.values():
        print(stock)
    print(f"Sectors listed: {', '.join(sorted(exchange.sectors))}")


def show_traders(exchange):
    print()
    for trader in exchange.traders.values():
        print(trader)


def show_portfolio(exchange):
    try:
        trader = exchange.get_trader(input("Trader ID: ").strip())
    except TradingError as err:
        print(f"  {err}")
        return
    print(f"\n{trader}")
    print(f"Available cash (not tied up in orders): ${trader.available_cash():,.2f}")
    if trader.holdings:
        print(f"{'TICKER':<7}{'SHARES':>8}{'PRICE':>12}{'VALUE':>14}")
        for ticker, shares in sorted(trader.holdings.items()):
            price = exchange.stocks[ticker].last_price
            print(f"{ticker:<7}{shares:>8}{price:>12,.2f}{shares * price:>14,.2f}")
    value = trader.portfolio_value(exchange.stocks)
    print(f"Total value: ${value:,.2f}  (P&L: ${value - trader.starting_value:,.2f})")
    if trader.open_orders:
        print("Open orders:")
        for order in trader.open_orders:
            print("  ", order)


def place_order(exchange):
    trader_id = input("Trader ID: ").strip()
    ticker = input("Ticker: ").strip()
    side = get_choice("BUY or SELL? ", ["BUY", "SELL"])
    quantity = get_int("Quantity: ", minimum=1)
    price = get_float("Limit price (leave blank for a market order): ", allow_blank=True)
    try:
        order = exchange.place_order(trader_id, ticker, side, quantity, price)
        print(f"  Order placed: {order}")
    except TradingError as err:
        print(f"  Order rejected: {err}")


def cancel_order(exchange):
    trader_id = input("Trader ID: ").strip()
    order_id = get_int("Order # to cancel: ", minimum=1)
    try:
        order = exchange.cancel_order(trader_id, order_id)
        print(f"  Cancelled: {order}")
    except TradingError as err:
        print(f"  {err}")


def show_order_book(exchange):
    try:
        stock = exchange.get_stock(input("Ticker: ").strip())
    except TradingError as err:
        print(f"  {err}")
        return
    print(exchange.books[stock.ticker].display())


def run_simulation(exchange):
    rounds = get_int("How many random orders to simulate? ", minimum=1)
    accepted, rejected = simulate(exchange, rounds)
    print(f"  Simulation done: {accepted} orders accepted, {rejected} rejected, "
          f"{len(exchange.trades)} total trades so far.")


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
MENU = """
========= STOCK TRADING SIMULATOR =========
 1. View stocks
 2. View traders
 3. View a portfolio
 4. Place an order
 5. Cancel an order
 6. View an order book
 7. Run random market simulation
 8. Generate analysis report
 0. Exit
"""


def main():
    exchange = load_exchange("data")
    seed_liquidity(exchange)
    print(f"Welcome to the {exchange.name}! {len(exchange.stocks)} stocks, "
          f"{len(exchange.traders)} traders loaded.")

    # dict mapping menu choices to functions - cleaner than a long if/elif chain
    actions = {1: show_stocks, 2: show_traders, 3: show_portfolio, 4: place_order,
               5: cancel_order, 6: show_order_book, 7: run_simulation, 8: generate_report}

    while True:
        print(MENU)
        choice = get_int("Choose an option: ")
        if choice == 0:
            print("Goodbye!")
            break
        action = actions.get(choice)
        if action is None:
            print("  Not a menu option.")
        else:
            action(exchange)


if __name__ == "__main__":
    main()
