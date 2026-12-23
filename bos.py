def find_last_swing_high(highs, swing_window=2):
    """
    Encontra o preço do topo (swing high) confirmado mais recente em uma lista de máximas.
    Uma vela `i` é um swing high quando sua máxima é maior que as `swing_window` velas
    anteriores e maiores/iguais às anteriores, e estritamente maior que as `swing_window` posteriores.
    """
    n = len(highs)
    if n < (2 * swing_window + 1):
        return None

    for i in range(n - swing_window - 1, swing_window - 1, -1):
        candidate = highs[i]
        left = highs[i - swing_window : i]
        right = highs[i + 1 : i + swing_window + 1]
        if all(candidate >= h for h in left) and all(candidate > h for h in right):
            return candidate
    return None


def detect_bos(df, lookback=20, swing_window=2, use_closed_candles=True):
    """
    Detecta Break of Structure (BoS) altista usando velas fechadas.

    Por padrão (`use_closed_candles=True`), ignora `iloc[-1]` (vela em formação) e verifica se
    a última vela fechada (`iloc[-2]`) rompeu e fechou acima do último swing high confirmado,
    enquanto a vela fechada anterior ainda estava abaixo ou igual a esse nível (evitando sinais repetidos).
    """
    if df is None:
        return False

    end_idx = len(df) - 1 if use_closed_candles else len(df)
    min_required = (2 * swing_window) + 2
    if end_idx < min_required:
        return False

    start_idx = max(0, end_idx - lookback - 1)
    highs_before_last = [float(df["high"].iloc[i]) for i in range(start_idx, end_idx - 1)]

    swing_high = find_last_swing_high(highs_before_last, swing_window=swing_window)
    if swing_high is None:
        return False

    last_close = float(df["close"].iloc[end_idx - 1])
    prev_close = float(df["close"].iloc[end_idx - 2])

    return last_close > swing_high and prev_close <= swing_high
