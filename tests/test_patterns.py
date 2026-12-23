import unittest
from patterns import is_rbr
from tests.helpers import make_candles


class TestRBRPattern(unittest.TestCase):
    def test_valid_rbr_on_closed_candles(self):
        # Rally 1 (alta forte), Base (corpo pequeno mantendo suporte), Rally 2 (alta rompendo base), vela em formação ignorada
        df = make_candles(
            [
                (100, 111, 99, 110),   # Rally 1: body=10, range=12 (83%)
                (110, 112, 108, 109),  # Base: body=1 <= 5, low=108 >= 99
                (109, 121, 108, 120),  # Rally 2: body=11, range=13 (85%), close=120 > high2(112) e > close1(110)
                (120, 120, 100, 101),  # Vela em formação (iloc[-1]): deve ser ignorada
            ]
        )
        self.assertTrue(is_rbr(df))

    def test_ignores_rbr_only_in_forming_candle(self):
        # RBR somente incluindo iloc[-1] não deve disparar quando use_closed_candles=True
        df = make_candles(
            [
                (95, 98, 94, 96),
                (100, 111, 99, 110),   # Rally 1
                (110, 112, 108, 109),  # Base
                (109, 121, 108, 120),  # Ainda em formação!
            ]
        )
        self.assertFalse(is_rbr(df, use_closed_candles=True))
        self.assertTrue(is_rbr(df, use_closed_candles=False))

    def test_rejects_inverted_bearish_pattern(self):
        # Padrão antigo invertido (baixa, alta, baixa) deve ser rejeitado
        df = make_candles(
            [
                (120, 121, 109, 110),  # Baixa
                (110, 113, 109, 112),  # Alta
                (112, 113, 100, 101),  # Baixa
                (101, 102, 100, 101),  # Formação
            ]
        )
        self.assertFalse(is_rbr(df))

    def test_rejects_large_base_candle(self):
        # Base com corpo grande demais (> 50% do Rally 1)
        df = make_candles(
            [
                (100, 111, 99, 110),   # body=10
                (110, 111, 102, 103),  # body=7 > 5
                (103, 120, 102, 119),
                (119, 120, 118, 119),
            ]
        )
        self.assertFalse(is_rbr(df))

    def test_rejects_weak_doji_rally(self):
        # Rally 2 com pavios enormes (corpo < 50% do range)
        df = make_candles(
            [
                (100, 111, 99, 110),
                (110, 112, 108, 109),
                (110, 130, 105, 115),  # body=5, range=25 (20%)
                (115, 116, 114, 115),
            ]
        )
        self.assertFalse(is_rbr(df))

    def test_rejects_short_dataframe(self):
        df = make_candles([(100, 110, 99, 109), (109, 111, 108, 110), (110, 120, 109, 119)])
        self.assertFalse(is_rbr(df, use_closed_candles=True))
        self.assertFalse(is_rbr(None))


if __name__ == "__main__":
    unittest.main()
