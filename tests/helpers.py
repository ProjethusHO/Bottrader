import math
import os
import sys
import tempfile
import types


class _IlocIndexer:
    def __init__(self, data):
        self._data = data

    def __getitem__(self, idx):
        return self._data[idx]


class MiniSeries:
    def __init__(self, values):
        self._values = list(values)
        self.iloc = _IlocIndexer(self._values)

    def __len__(self):
        return len(self._values)


class MiniDataFrame:
    """
    Implementação leve compatível com o subconjunto de pandas.DataFrame usado nos módulos,
    permitindo executar a suíte de testes mesmo sem dependências externas instaladas.
    """

    def __init__(self, rows):
        self._rows = list(rows)
        self.iloc = _IlocIndexer(self._rows)

    def __len__(self):
        return len(self._rows)

    def __getitem__(self, column):
        return MiniSeries([row[column] for row in self._rows])


def make_candles(ohlc_list, start_ts=1700000000):
    """
    Constrói um MiniDataFrame a partir de tuplas (open, high, low, close).
    """
    rows = []
    for i, (o, h, l, c) in enumerate(ohlc_list):
        rows.append(
            {
                "timestamp": f"2026-01-01 {i:02d}:00:00",
                "open": float(o),
                "high": float(h),
                "low": float(l),
                "close": float(c),
                "volume": 100.0,
            }
        )
    return MiniDataFrame(rows)


def install_dependency_stubs():
    """
    Registra stubs leves para bibliotecas de terceiros quando não estiverem instaladas no ambiente.
    """
    if "LOG_FILE" not in os.environ:
        tmpdir = tempfile.mkdtemp(prefix="bottrader_unittest_")
        os.environ["LOG_FILE"] = os.path.join(tmpdir, "test.log")
        os.environ["POSITIONS_FILE"] = os.path.join(tmpdir, "positions.json")

    if "ccxt" not in sys.modules:
        try:
            import ccxt  # noqa: F401
        except ImportError:
            ccxt_stub = types.ModuleType("ccxt")
            ccxt_stub.binance = lambda cfg: FakeExchange()
            sys.modules["ccxt"] = ccxt_stub

    if "pandas" not in sys.modules:
        try:
            import pandas  # noqa: F401
        except ImportError:
            pd_stub = types.ModuleType("pandas")
            pd_stub.DataFrame = lambda rows, columns: rows
            pd_stub.to_datetime = lambda s, unit="ms": s
            sys.modules["pandas"] = pd_stub

    if "requests" not in sys.modules:
        try:
            import requests  # noqa: F401
        except ImportError:
            req_stub = types.ModuleType("requests")

            class _ReqExc(Exception):
                pass

            req_stub.exceptions = types.SimpleNamespace(RequestException=_ReqExc)
            req_stub.post = lambda url, json=None, timeout=None: types.SimpleNamespace(
                raise_for_status=lambda: None
            )
            sys.modules["requests"] = req_stub

    if "dotenv" not in sys.modules:
        try:
            import dotenv  # noqa: F401
        except ImportError:
            dotenv_stub = types.ModuleType("dotenv")
            dotenv_stub.load_dotenv = lambda: False
            sys.modules["dotenv"] = dotenv_stub


class FakeExchange:
    """
    Simulador determinístico da API CCXT da Binance para testes unitários.
    """

    def __init__(self, ticker_price=500000.0, brl_balance=500.0, btc_balance=0.0):
        self.markets = None
        self.ticker_price = ticker_price
        self.balances = {"BRL": brl_balance, "BTC": btc_balance}
        self.fail_sell = False
        self.orders_created = []
        self.sandbox = False

    def set_sandbox_mode(self, flag):
        self.sandbox = flag

    def load_markets(self):
        self.markets = {
            "BTC/BRL": {
                "precision": {"amount": 5},
                "limits": {"amount": {"min": 0.00001}, "cost": {"min": 10.0}},
            },
            "ETH/BRL": {
                "precision": {"amount": 4},
                "limits": {"amount": {"min": 0.0001}, "cost": {"min": 10.0}},
            },
        }
        return self.markets

    def market(self, symbol):
        return self.markets[symbol]

    def amount_to_precision(self, symbol, amount):
        decimals = self.markets[symbol]["precision"]["amount"]
        factor = 10 ** decimals
        return f"{math.floor(amount * factor) / factor:.{decimals}f}"

    def fetch_ticker(self, symbol):
        return {"last": self.ticker_price}

    def fetch_balance(self):
        return {"free": dict(self.balances)}

    def create_market_order(self, symbol, side, amount):
        self.orders_created.append((symbol, side, amount))
        if side == "sell" and self.fail_sell:
            raise RuntimeError("Simulated exchange sell failure")

        base_asset = symbol.split("/")[0]
        if side == "buy":
            fee_base = round(amount * 0.001, 8)
            self.balances["BRL"] -= amount * self.ticker_price
            self.balances[base_asset] = self.balances.get(base_asset, 0.0) + (amount - fee_base)
            return {
                "id": f"buy-{len(self.orders_created)}",
                "price": None,
                "average": self.ticker_price,
                "filled": amount,
                "cost": amount * self.ticker_price,
                "fees": [{"currency": base_asset, "cost": fee_base}],
            }

        self.balances[base_asset] = self.balances.get(base_asset, 0.0) - amount
        return {
            "id": f"sell-{len(self.orders_created)}",
            "price": None,
            "average": self.ticker_price,
            "filled": amount,
        }
