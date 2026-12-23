import unittest
from bos import detect_bos, find_last_swing_high
from tests.helpers import make_candles


class TestBoSDetection(unittest.TestCase):
    def test_find_last_swing_high(self):
        highs = [100, 105, 115, 110, 108, 112, 120, 114, 111]
        self.assertEqual(find_last_swing_high(highs, swing_window=2), 120)

    def test_valid_bullish_bos_on_closed_candle(self):
        # Swing high confirmado em 115 (índice 2), seguido de recuo e rompimento na vela fechada iloc[-2]
        df = make_candles(
            [
                (95, 100, 94, 99),
                (99, 108, 98, 107),
                (107, 115, 106, 114),  # Swing high confirmado = 115
                (114, 112, 105, 106),
                (106, 110, 104, 109),
                (109, 114, 108, 113),  # Vela anterior ainda fechou <= 115
                (113, 120, 112, 118),  # Última vela fechada (iloc[-2]): fecha 118 > 115 -> BoS!
                (118, 119, 110, 111),  # Vela em formação (iloc[-1]): ignorada
            ]
        )
        self.assertTrue(detect_bos(df, swing_window=2, use_closed_candles=True))

    def test_does_not_retrigger_after_breakout_candle(self):
        # Se a vela anterior (iloc[-3]) já fechou acima do swing high, não deve disparar novamente
        df = make_candles(
            [
                (95, 100, 94, 99),
                (99, 108, 98, 107),
                (107, 115, 106, 114),  # Swing high = 115
                (114, 112, 105, 106),
                (106, 110, 104, 109),
                (109, 120, 108, 118),  # Já rompeu 115 aqui!
                (118, 125, 117, 122),  # Vela seguinte: não é um novo rompimento do mesmo topo
                (122, 124, 121, 123),  # Vela em formação
            ]
        )
        self.assertFalse(detect_bos(df, swing_window=2, use_closed_candles=True))

    def test_ignores_breakout_only_in_forming_candle(self):
        df = make_candles(
            [
                (95, 100, 94, 99),
                (99, 108, 98, 107),
                (107, 115, 106, 114),  # Swing high = 115
                (114, 112, 105, 106),
                (106, 110, 104, 109),
                (109, 114, 108, 113),  # Última fechada <= 115
                (113, 120, 112, 119),  # Em formação (iloc[-1]) rompendo 115 -> deve ignorar
            ]
        )
        self.assertFalse(detect_bos(df, swing_window=2, use_closed_candles=True))
        self.assertTrue(detect_bos(df, swing_window=2, use_closed_candles=False))

    def test_rejects_when_close_stays_below_swing_high(self):
        df = make_candles(
            [
                (95, 100, 94, 99),
                (99, 108, 98, 107),
                (107, 115, 106, 114),
                (114, 112, 105, 106),
                (106, 110, 104, 109),
                (109, 116, 108, 114),  # Pavio passou de 115, mas fechamento ficou em 114 <= 115
                (114, 115, 110, 112),  # Em formação
            ]
        )
        self.assertFalse(detect_bos(df, swing_window=2, use_closed_candles=True))

    def test_handles_short_or_none_dataframe(self):
        self.assertFalse(detect_bos(None))
        df = make_candles([(100, 105, 99, 104), (104, 110, 103, 109)])
        self.assertFalse(detect_bos(df))


if __name__ == "__main__":
    unittest.main()
