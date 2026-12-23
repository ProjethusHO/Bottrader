import json
import os
from config import POSITIONS_FILE
from logger import get_logger

logger = get_logger("storage")


def default_position(last_signal_candle=None):
    return {
        "active": False,
        "entry_price": 0.0,
        "amount": 0.0,
        "opened_at": None,
        "paper": False,
        "last_signal_candle": last_signal_candle,
    }


def load_positions(symbols, filepath=POSITIONS_FILE):
    """
    Carrega as posições persistidas em JSON e garante entradas válidas para todos os símbolos.
    Posições ativas salvas anteriormente são preservadas mesmo que o símbolo não esteja na lista atual.
    """
    positions = {symbol: default_position() for symbol in symbols}

    if not os.path.exists(filepath):
        return positions

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            saved = json.load(f)

        if not isinstance(saved, dict):
            logger.warning("Arquivo de posições %s inválido; iniciando estado limpo.", filepath)
            return positions

        for symbol, data in saved.items():
            if not isinstance(data, dict):
                continue
            active = bool(data.get("active", False))
            if symbol in positions or active:
                positions[symbol] = {
                    "active": active,
                    "entry_price": float(data.get("entry_price") or 0.0),
                    "amount": float(data.get("amount") or 0.0),
                    "opened_at": data.get("opened_at"),
                    "paper": bool(data.get("paper", False)),
                    "last_signal_candle": data.get("last_signal_candle"),
                }

        active_symbols = [s for s, p in positions.items() if p["active"]]
        if active_symbols:
            logger.info("Posições abertas restauradas de %s: %s", filepath, active_symbols)
    except (OSError, ValueError, TypeError) as e:
        logger.error("Erro ao carregar posições de %s: %s", filepath, e)

    return positions


def save_positions(positions, filepath=POSITIONS_FILE):
    """
    Salva o dicionário de posições de forma atômica em JSON.
    """
    tmp_path = f"{filepath}.tmp"
    try:
        parent = os.path.dirname(os.path.abspath(filepath))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(positions, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, filepath)
        return True
    except OSError as e:
        logger.error("Erro ao salvar posições em %s: %s", filepath, e)
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False
