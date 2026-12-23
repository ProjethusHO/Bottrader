import math
import os
import tempfile
import unittest
from unittest.mock import patch

from tests.helpers import FakeExchange, install_dependency_stubs, make_candles

install_dependency_stubs()

import main  # noqa: E402
import storage  # noqa: E402
import trading  # noqa: E402


class TestTradingAndBotFlow(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="bottrader_flow_")
        self.positions_file = os.path.join(self.tmpdir, "positions.json")
        self.exchange = FakeExchange(ticker_price=500000.0, brl_balance=500.0, btc_balance=0.0)
        self.exchange.load_markets()

        # DataFrame com padrão RBR válido nas velas fechadas
        self.rbr_df = make_candles(
            [
                (100, 111, 99, 110),
                (110, 112, 108, 109),
                (109, 121, 108, 120),
                (120, 121, 119, 120),
            ]
        )

    def test_executed_price_and_fee_deduction(self):
        self.assertEqual(
            trading.get_executed_price(self.exchange, {"price": None, "average": 350000.0}, "BTC/BRL"),
            350000.0,
        )
        self.assertEqual(
            trading.get_executed_price(
                self.exchange, {"price": None, "average": None, "cost": 100.0, "filled": 0.0002}, "BTC/BRL"
            ),
            500000.0,
        )
        net_btc = trading.get_executed_amount(
            {"filled": 0.001, "fees": [{"currency": "BTC", "cost": 0.000001}]},
            "BTC/BRL",
        )
        self.assertTrue(math.isclose(net_btc, 0.000999, rel_tol=1e-9))

    def test_calculate_amount_respects_precision_and_min_notional(self):
        self.assertEqual(trading.calculate_amount(self.exchange, "BTC/BRL", 100.0), 0.0002)
        self.assertEqual(trading.calculate_amount(self.exchange, "BTC/BRL", 5.0), 0.0)

    def test_anti_spam_alert_only_once_per_closed_candle(self):
        positions = storage.load_positions(["BTC/BRL"], filepath=self.positions_file)
        with (
            patch.object(main, "TRADING_ENABLED", False),
            patch.object(main, "PAPER_TRADING", False),
            patch.object(main, "get_ohlcv", return_value=self.rbr_df),
            patch.object(main, "send_telegram_alert") as mock_alert,
        ):
            main.process_symbol(self.exchange, positions, "BTC/BRL", positions_file=self.positions_file)
            main.process_symbol(self.exchange, positions, "BTC/BRL", positions_file=self.positions_file)
            self.assertEqual(mock_alert.call_count, 1)

            # Simula reinício mantendo positions.json: mesma vela continua bloqueada contra spam
            reloaded = storage.load_positions(["BTC/BRL"], filepath=self.positions_file)
            main.process_symbol(self.exchange, reloaded, "BTC/BRL", positions_file=self.positions_file)
            self.assertEqual(mock_alert.call_count, 1)

    def test_paper_trading_full_cycle_take_profit(self):
        positions = storage.load_positions(["BTC/BRL"], filepath=self.positions_file)
        with (
            patch.object(main, "TRADING_ENABLED", False),
            patch.object(main, "PAPER_TRADING", True),
            patch.object(main, "get_ohlcv", return_value=self.rbr_df),
            patch.object(main, "send_telegram_alert") as mock_alert,
        ):
            # Abre posição simulada sem enviar ordem real à exchange
            main.process_symbol(self.exchange, positions, "BTC/BRL", positions_file=self.positions_file)
            self.assertTrue(positions["BTC/BRL"]["active"])
            self.assertTrue(positions["BTC/BRL"]["paper"])
            self.assertEqual(len(self.exchange.orders_created), 0)

            # Preço sobe +25% (acima do Take Profit de 20%) -> fecha posição simulada
            self.exchange.ticker_price = 625000.0
            main.process_symbol(self.exchange, positions, "BTC/BRL", positions_file=self.positions_file)
            self.assertFalse(positions["BTC/BRL"]["active"])
            self.assertEqual(len(self.exchange.orders_created), 0)
            self.assertTrue(any("TAKE PROFIT" in str(call) and "[PAPER]" in str(call) for call in mock_alert.call_args_list))

    def test_paper_position_never_triggers_real_sell_when_trading_enabled(self):
        positions = storage.load_positions(["BTC/BRL"], filepath=self.positions_file)
        positions["BTC/BRL"] = {
            "active": True,
            "entry_price": 500000.0,
            "amount": 0.0002,
            "opened_at": "2026-01-01T00:00:00",
            "paper": True,
            "last_signal_candle": "2026-01-01 02:00:00",
        }
        self.exchange.ticker_price = 400000.0  # -20% (Stop Loss)
        with (
            patch.object(main, "TRADING_ENABLED", True),
            patch.object(main, "send_telegram_alert"),
        ):
            main.process_symbol(self.exchange, positions, "BTC/BRL", positions_file=self.positions_file)
            self.assertFalse(positions["BTC/BRL"]["active"])
            self.assertEqual(len(self.exchange.orders_created), 0)

    def test_real_trading_sell_failure_keeps_position_active_and_retries(self):
        positions = storage.load_positions(["BTC/BRL"], filepath=self.positions_file)
        with (
            patch.object(main, "TRADING_ENABLED", True),
            patch.object(main, "get_ohlcv", return_value=self.rbr_df),
            patch.object(main, "send_telegram_alert"),
        ):
            main.process_symbol(self.exchange, positions, "BTC/BRL", positions_file=self.positions_file)
            self.assertTrue(positions["BTC/BRL"]["active"])
            self.assertFalse(positions["BTC/BRL"]["paper"])

            # Stop Loss acionado, mas a venda falha -> posição permanece ativa
            self.exchange.ticker_price = 425000.0
            self.exchange.fail_sell = True
            main.process_symbol(self.exchange, positions, "BTC/BRL", positions_file=self.positions_file)
            self.assertTrue(positions["BTC/BRL"]["active"])

            # Próximo ciclo: venda bem-sucedida com quantidade ajustada ao saldo livre
            self.exchange.fail_sell = False
            main.process_symbol(self.exchange, positions, "BTC/BRL", positions_file=self.positions_file)
            self.assertFalse(positions["BTC/BRL"]["active"])
            last_order = self.exchange.orders_created[-1]
            self.assertEqual(last_order[1], "sell")
            self.assertEqual(last_order[2], 0.00019)

    def test_evaluate_buy_signal_modes(self):
        with (
            patch.object(main, "is_rbr", return_value=True),
            patch.object(main, "detect_bos", return_value=False),
        ):
            self.assertEqual(main.evaluate_buy_signal(self.rbr_df, "ANY"), (True, ["RBR"]))
            self.assertEqual(main.evaluate_buy_signal(self.rbr_df, "BOTH"), (False, ["RBR"]))
            self.assertEqual(main.evaluate_buy_signal(self.rbr_df, "RBR"), (True, ["RBR"]))
            self.assertEqual(main.evaluate_buy_signal(self.rbr_df, "BOS"), (False, []))

    def test_parse_args_once_flag(self):
        args = main.parse_args(["--once", "--no-antigravity"])
        self.assertTrue(args.once)
        self.assertTrue(args.no_antigravity)

    def test_create_exchange_uses_public_data_api_when_trading_disabled(self):
        class StubBinance:
            def __init__(self, cfg):
                self.cfg = cfg
                self.urls = {"api": {"public": "https://api.binance.com/api/v3", "sapi": "https://api.binance.com/sapi/v1"}}
                self.options = {}
                self.sandbox = False

            def set_sandbox_mode(self, flag):
                self.sandbox = flag

            def load_markets(self):
                return {}

        with (
            patch.object(main.ccxt, "binance", side_effect=StubBinance),
            patch.object(main, "TRADING_ENABLED", False),
            patch.object(main, "BINANCE_PUBLIC_DATA_API", True),
        ):
            ex = main.create_exchange()
            self.assertEqual(ex.urls["api"]["public"], main.BINANCE_PUBLIC_DATA_URL)
            self.assertFalse(ex.sandbox)
            self.assertNotIn("apiKey", ex.cfg)


if __name__ == "__main__":
    unittest.main()
