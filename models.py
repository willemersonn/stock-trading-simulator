"""
models.py - Core classes for the Stock Trading Simulator.

How the pieces fit together:
    Exchange  -> owns every Stock, Trader, and OrderBook, and records every trade
    OrderBook -> one per stock; holds the waiting buy orders (bids) and sell orders (asks)
    Order     -> a request to buy or sell (LimitOrder or MarketOrder)
    Trader    -> has cash and holdings (RetailTrader or InstitutionalTrader)
    Stock     -> a ticker with a price that moves every time a trade happens
"""


# ---------------------------------------------------------------------------
# Custom exceptions
# Every rejected order raises one of these, so main.py can catch them all
# with a single `except TradingError` and show a friendly message.
# ---------------------------------------------------------------------------
class TradingError(Exception):
    """Base class for every trading-related error."""


class InvalidOrderError(TradingError):
    """The order itself is malformed (bad side, quantity, or price)."""


class InsufficientFundsError(TradingError):
    """The buyer doesn't have enough available cash."""


class InsufficientSharesError(TradingError):
    """The seller doesn't own enough available shares."""


class UnknownTickerError(TradingError):
    """The ticker isn't listed on the exchange."""


class UnknownTraderError(TradingError):
    """No trader exists with that ID."""


# ---------------------------------------------------------------------------
# Stock
# ---------------------------------------------------------------------------
class Stock:
    def __init__(self, ticker, name, sector, price):
        if price <= 0:
            raise ValueError(f"Price for {ticker} must be positive.")
        self.ticker = ticker.upper()
        self.name = name
        self.sector = sector
        self.last_price = round(float(price), 2)
        self.price_history = [self.last_price]   # list: every price it has traded at

    def update_price(self, new_price):
        """Called by the Exchange after each trade."""
        self.last_price = round(new_price, 2)
        self.price_history.append(self.last_price)

    def __str__(self):
        return f"{self.ticker:<6} {self.name:<24} {self.sector:<14} ${self.last_price:>9,.2f}"


# ---------------------------------------------------------------------------
# Traders (inheritance: two kinds of trader with different commission rates)
# ---------------------------------------------------------------------------
class Trader:
    commission_rate = 0.0        # subclasses override this
    trader_type = "Generic"

    def __init__(self, trader_id, name, cash):
        if cash < 0:
            raise ValueError("Starting cash can't be negative.")
        self.trader_id = trader_id.upper()
        self.name = name
        self.cash = float(cash)
        self.holdings = {}       # dict: ticker -> number of shares
        self.open_orders = []    # list: this trader's orders still waiting in a book
        self.starting_value = None   # set once the market is fully set up

    # --- helpers -----------------------------------------------------------
    def shares_of(self, ticker):
        return self.holdings.get(ticker, 0)

    def commission(self, trade_value):
        return round(trade_value * self.commission_rate, 2)

    def committed_cash(self):
        """Cash already promised to open BUY limit orders (incl. commission)."""
        return sum(o.remaining * o.price * (1 + self.commission_rate)
                   for o in self.open_orders if o.side == "BUY")

    def committed_shares(self, ticker):
        """Shares already promised to open SELL orders for this ticker."""
        return sum(o.remaining for o in self.open_orders
                   if o.side == "SELL" and o.ticker == ticker)

    def available_cash(self):
        return self.cash - self.committed_cash()

    def available_shares(self, ticker):
        return self.shares_of(ticker) - self.committed_shares(ticker)

    def portfolio_value(self, stocks):
        """Cash + every holding valued at its latest price. `stocks` is the exchange's dict."""
        holdings_value = sum(shares * stocks[t].last_price for t, shares in self.holdings.items())
        return self.cash + holdings_value

    def __str__(self):
        return f"[{self.trader_id}] {self.name} ({self.trader_type}) - cash ${self.cash:,.2f}"


class RetailTrader(Trader):
    commission_rate = 0.001      # 0.10% per trade
    trader_type = "Retail"


class InstitutionalTrader(Trader):
    commission_rate = 0.0002     # 0.02% per trade - big players get better rates
    trader_type = "Institutional"


# ---------------------------------------------------------------------------
# Orders (inheritance + polymorphism: each order type decides if it can match)
# ---------------------------------------------------------------------------
class Order:
    _next_id = 1                 # class variable shared by every order -> unique IDs
    order_type = "BASE"
    price = None

    def __init__(self, trader, ticker, side, quantity):
        side = side.upper()
        if side not in ("BUY", "SELL"):
            raise InvalidOrderError("Side must be BUY or SELL.")
        if not isinstance(quantity, int) or quantity <= 0:
            raise InvalidOrderError("Quantity must be a positive whole number.")

        self.order_id = Order._next_id
        Order._next_id += 1
        self.trader = trader
        self.ticker = ticker
        self.side = side
        self.quantity = quantity
        self.remaining = quantity
        self.status = "OPEN"

    def filled_quantity(self):
        return self.quantity - self.remaining

    def is_filled(self):
        return self.remaining == 0

    def can_match(self, resting_price):
        """Each subclass decides whether it's willing to trade at `resting_price`."""
        raise NotImplementedError

    def __str__(self):
        price_txt = f"@ ${self.price:,.2f}" if self.price is not None else "@ MARKET"
        return (f"#{self.order_id:<4} {self.trader.trader_id:<5} {self.side:<4} "
                f"filled {self.filled_quantity():>5}/{self.quantity:<5} {self.ticker:<5} {price_txt} [{self.status}]")


class LimitOrder(Order):
    order_type = "LIMIT"

    def __init__(self, trader, ticker, side, quantity, price):
        super().__init__(trader, ticker, side, quantity)
        if price <= 0:
            raise InvalidOrderError("Limit price must be positive.")
        self.price = round(float(price), 2)

    def can_match(self, resting_price):
        # A buyer only pays up to their limit; a seller only accepts at least their limit.
        if self.side == "BUY":
            return resting_price <= self.price
        return resting_price >= self.price


class MarketOrder(Order):
    order_type = "MARKET"

    def can_match(self, resting_price):
        return True              # market orders take whatever price is available


# ---------------------------------------------------------------------------
# OrderBook - waiting orders for ONE stock
# ---------------------------------------------------------------------------
class OrderBook:
    def __init__(self, ticker):
        self.ticker = ticker
        self.bids = []           # BUY orders, highest price first
        self.asks = []           # SELL orders, lowest price first

    def add(self, order):
        # Python's sort is "stable": orders at the same price keep their arrival order,
        # which gives us price-time priority for free.
        if order.side == "BUY":
            self.bids.append(order)
            self.bids.sort(key=lambda o: o.price, reverse=True)
        else:
            self.asks.append(order)
            self.asks.sort(key=lambda o: o.price)

    def remove(self, order):
        book_side = self.bids if order.side == "BUY" else self.asks
        if order in book_side:
            book_side.remove(order)

    def best_opposite(self, side):
        """The best waiting order an incoming `side` order could trade against."""
        opposite = self.asks if side == "BUY" else self.bids
        return opposite[0] if opposite else None

    def spread(self):
        if self.bids and self.asks:
            return round(self.asks[0].price - self.bids[0].price, 2)
        return None

    def display(self, depth=5):
        lines = [f"--- Order book: {self.ticker} ---", "  ASKS (sellers)"]
        for o in reversed(self.asks[:depth]):
            lines.append(f"     ${o.price:>9,.2f}  x {o.remaining:<5} ({o.trader.trader_id})")
        lines.append(f"  ---- spread: {self.spread()} ----")
        for o in self.bids[:depth]:
            lines.append(f"     ${o.price:>9,.2f}  x {o.remaining:<5} ({o.trader.trader_id})")
        lines.append("  BIDS (buyers)")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Exchange - runs the whole market
# ---------------------------------------------------------------------------
class Exchange:
    TRADE_COLUMNS = ("trade_id", "step", "ticker", "buyer_id", "seller_id", "quantity", "price")

    def __init__(self, name):
        self.name = name
        self.stocks = {}         # ticker -> Stock
        self.traders = {}        # trader_id -> Trader
        self.books = {}          # ticker -> OrderBook
        self.orders = {}         # order_id -> Order (lets us look orders up to cancel them)
        self.sectors = set()     # set: unique sectors listed on the exchange
        self.trades = []         # list of tuples, one per trade (see TRADE_COLUMNS)
        self.rejections = []     # list of tuples: (step, trader_id, ticker, side, reason)
        self.step = 0            # simulated clock: +1 every order

    # --- setup -------------------------------------------------------------
    def list_stock(self, stock):
        if stock.ticker in self.stocks:
            raise ValueError(f"{stock.ticker} is already listed.")
        self.stocks[stock.ticker] = stock
        self.books[stock.ticker] = OrderBook(stock.ticker)
        self.sectors.add(stock.sector)

    def add_trader(self, trader):
        if trader.trader_id in self.traders:
            raise ValueError(f"Trader ID {trader.trader_id} already exists.")
        self.traders[trader.trader_id] = trader

    def record_starting_values(self):
        """Snapshot every trader's value so we can measure P&L later."""
        for trader in self.traders.values():
            trader.starting_value = trader.portfolio_value(self.stocks)

    # --- lookups -----------------------------------------------------------
    def get_trader(self, trader_id):
        trader = self.traders.get(trader_id.upper())
        if trader is None:
            raise UnknownTraderError(f"No trader with ID '{trader_id}'.")
        return trader

    def get_stock(self, ticker):
        stock = self.stocks.get(ticker.upper())
        if stock is None:
            raise UnknownTickerError(f"'{ticker}' isn't listed on {self.name}.")
        return stock

    # --- placing orders ----------------------------------------------------
    def place_order(self, trader_id, ticker, side, quantity, price=None):
        """Create, validate, and match an order. price=None means a market order."""
        self.step += 1
        try:
            trader = self.get_trader(trader_id)
            stock = self.get_stock(ticker)
            if price is None:
                order = MarketOrder(trader, stock.ticker, side, quantity)
            else:
                order = LimitOrder(trader, stock.ticker, side, quantity, price)
            self._validate(order)
        except TradingError as err:
            # Log the rejection for the analysis report, then pass the error up.
            self.rejections.append((self.step, trader_id.upper(), ticker.upper(),
                                    str(side).upper(), type(err).__name__))
            raise

        self.orders[order.order_id] = order
        self._match(order)

        # Whatever didn't fill: limit orders wait in the book, market orders are dropped.
        if order.is_filled():
            order.status = "FILLED"
        elif order.order_type == "LIMIT":
            order.status = "PARTIAL" if order.filled_quantity() > 0 else "OPEN"
            self.books[order.ticker].add(order)
            trader.open_orders.append(order)
        else:
            order.status = "PARTIAL" if order.filled_quantity() > 0 else "CANCELLED"
        return order

    def _validate(self, order):
        trader = order.trader
        if order.side == "SELL":
            if trader.available_shares(order.ticker) < order.quantity:
                raise InsufficientSharesError(
                    f"{trader.trader_id} only has {trader.available_shares(order.ticker)} "
                    f"available shares of {order.ticker}.")
        elif order.order_type == "LIMIT":
            cost = order.quantity * order.price * (1 + trader.commission_rate)
            if trader.available_cash() < cost:
                raise InsufficientFundsError(
                    f"Order needs ${cost:,.2f} but {trader.trader_id} has "
                    f"${trader.available_cash():,.2f} available.")
        elif self.books[order.ticker].best_opposite("BUY") is None:
            raise InvalidOrderError(f"No sellers for {order.ticker} right now.")

    def _match(self, order):
        """
        RECURSIVE matching: fill as much as possible against the single best
        opposite order, then call itself again on whatever is left.

        Base cases (stop recursing):
          1. the order is completely filled
          2. there is nothing on the other side of the book
          3. the best price on the other side is worse than this order accepts
          4. the best opposite order belongs to the same trader (no self-trading)
          5. a market buyer can't afford even one more share
        """
        if order.is_filled():                                   # base case 1
            return
        book = self.books[order.ticker]
        resting = book.best_opposite(order.side)
        if resting is None:                                     # base case 2
            return
        if not order.can_match(resting.price):                  # base case 3
            return
        if resting.trader is order.trader:                      # base case 4
            return

        price = resting.price    # trades happen at the price of the order already waiting
        qty = min(order.remaining, resting.remaining)

        if order.side == "BUY":
            buyer, seller = order.trader, resting.trader
            if order.order_type == "MARKET":
                per_share = price * (1 + buyer.commission_rate)
                qty = min(qty, int(buyer.available_cash() // per_share))
                if qty == 0:                                    # base case 5
                    return
        else:
            buyer, seller = resting.trader, order.trader

        # Update the orders BEFORE moving money so the buyer's committed cash
        # (from a resting buy order) is released correctly.
        order.remaining -= qty
        resting.remaining -= qty
        self._execute(buyer, seller, order.ticker, qty, price)

        if resting.is_filled():
            resting.status = "FILLED"
            book.remove(resting)
            resting.trader.open_orders.remove(resting)
        else:
            resting.status = "PARTIAL"

        self._match(order)                                      # recursive call

    def _execute(self, buyer, seller, ticker, qty, price):
        value = qty * price
        buyer.cash -= value + buyer.commission(value)
        seller.cash += value - seller.commission(value)

        buyer.holdings[ticker] = buyer.shares_of(ticker) + qty
        seller.holdings[ticker] = seller.shares_of(ticker) - qty
        if seller.holdings[ticker] == 0:
            del seller.holdings[ticker]

        self.stocks[ticker].update_price(price)
        trade = (len(self.trades) + 1, self.step, ticker,
                 buyer.trader_id, seller.trader_id, qty, price)   # tuple = fixed record
        self.trades.append(trade)

    # --- cancelling --------------------------------------------------------
    def cancel_order(self, trader_id, order_id):
        trader = self.get_trader(trader_id)
        order = self.orders.get(order_id)
        if order is None or order.trader is not trader:
            raise InvalidOrderError(f"{trader.trader_id} has no order #{order_id}.")
        if order not in trader.open_orders:
            raise InvalidOrderError(f"Order #{order_id} is already {order.status}.")
        self.books[order.ticker].remove(order)
        trader.open_orders.remove(order)
        order.status = "CANCELLED"
        return order
