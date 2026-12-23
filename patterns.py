def is_rbr(df, use_closed_candles=True, min_rally_body_ratio=0.5, max_base_body_ratio=0.5):
    """
    Detecta o padrão Rally-Base-Rally (RBR) de continuação altista usando velas fechadas.

    Por padrão (`use_closed_candles=True`), ignora `iloc[-1]` (vela em formação) e analisa
    as 3 últimas velas fechadas (`iloc[-4]`, `iloc[-3]` e `iloc[-2]`):
      1. Rally 1: vela de alta com corpo forte em relação à amplitude total.
      2. Base: vela de consolidação com corpo pequeno em relação ao Rally 1, sem perder a mínima do Rally 1.
      3. Rally 2: vela de alta com corpo forte que rompe e fecha acima da máxima da Base e do fechamento do Rally 1.
    """
    min_len = 4 if use_closed_candles else 3
    if df is None or len(df) < min_len:
        return False

    idx1, idx2, idx3 = (-4, -3, -2) if use_closed_candles else (-3, -2, -1)

    o1, h1, l1, c1 = float(df["open"].iloc[idx1]), float(df["high"].iloc[idx1]), float(df["low"].iloc[idx1]), float(df["close"].iloc[idx1])
    o2, h2, l2, c2 = float(df["open"].iloc[idx2]), float(df["high"].iloc[idx2]), float(df["low"].iloc[idx2]), float(df["close"].iloc[idx2])
    o3, h3, l3, c3 = float(df["open"].iloc[idx3]), float(df["high"].iloc[idx3]), float(df["low"].iloc[idx3]), float(df["close"].iloc[idx3])

    # 1. Rally 1 deve ser vela de alta expressiva
    body1 = c1 - o1
    range1 = h1 - l1
    if body1 <= 0 or range1 <= 0 or (body1 / range1) < min_rally_body_ratio:
        return False

    # 2. Base deve ter corpo contido e manter suporte acima da mínima do Rally 1
    body2 = abs(c2 - o2)
    if body2 > body1 * max_base_body_ratio:
        return False
    if l2 < l1:
        return False

    # 3. Rally 2 deve ser vela de alta expressiva rompendo a base para cima
    body3 = c3 - o3
    range3 = h3 - l3
    if body3 <= 0 or range3 <= 0 or (body3 / range3) < min_rally_body_ratio:
        return False

    return c3 > h2 and c3 > c1
