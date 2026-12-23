import math
from logger import get_logger
from telegram_alert import send_telegram_alert

logger = get_logger("trading")


def _ensure_markets_loaded(exchange):
    """
    Garante que os metadados dos mercados (precisão e limites) estejam carregados.
    """
    if not getattr(exchange, "markets", None) and hasattr(exchange, "load_markets"):
        exchange.load_markets()


def format_amount(exchange, symbol, amount):
    """
    Ajusta a quantidade conforme a precisão (stepSize) exigida pela exchange.
    """
    if amount is None or amount <= 0:
        return 0.0

    try:
        _ensure_markets_loaded(exchange)
        if hasattr(exchange, "amount_to_precision"):
            formatted = float(exchange.amount_to_precision(symbol, amount))
            return formatted if formatted > 0 else 0.0
    except Exception as e:
        logger.warning("Não foi possível formatar precisão para %s (qtd=%s): %s", symbol, amount, e)

    return float(amount)


def validate_order_limits(exchange, symbol, amount, price=None):
    """
    Valida se a quantidade e o valor nocional atendem aos limites mínimos da exchange.
    """
    if amount is None or amount <= 0:
        logger.warning("Quantidade inválida para %s: %s", symbol, amount)
        return False

    try:
        _ensure_markets_loaded(exchange)
        if not hasattr(exchange, "market") or not getattr(exchange, "markets", None):
            return True

        market = exchange.market(symbol)
        limits = market.get("limits", {}) or {}

        min_amount = (limits.get("amount") or {}).get("min")
        if min_amount is not None and amount < float(min_amount):
            logger.warning(
                "Quantidade %.8f abaixo do mínimo permitido (%.8f) para %s.",
                amount,
                float(min_amount),
                symbol,
            )
            return False

        min_cost = (limits.get("cost") or {}).get("min")
        if min_cost is not None:
            ref_price = price if (price is not None and price > 0) else get_current_price(exchange, symbol)
            if ref_price is None or ref_price <= 0:
                logger.warning("Preço indisponível para validar valor mínimo (minNotional) de %s.", symbol)
                return False
            estimated_cost = amount * ref_price
            if estimated_cost < float(min_cost):
                logger.warning(
                    "Valor estimado (%.4f) abaixo do mínimo permitido (%.4f) para %s.",
                    estimated_cost,
                    float(min_cost),
                    symbol,
                )
                return False
    except Exception as e:
        logger.warning("Falha ao validar limites de mercado para %s: %s", symbol, e)

    return True


def create_market_order(exchange, symbol, side, amount):
    """
    Cria uma ordem a mercado na Binance respeitando precisão e limites mínimos.
    """
    formatted_amount = format_amount(exchange, symbol, amount)
    if not validate_order_limits(exchange, symbol, formatted_amount):
        msg = f"⚠️ Ordem de {side.upper()} cancelada para {symbol}: quantidade/valor abaixo do limite mínimo ({formatted_amount})."
        logger.warning(msg)
        send_telegram_alert(msg)
        return None

    try:
        order = exchange.create_market_order(symbol, side, formatted_amount)
        if not order:
            msg = f"❌ Ordem de {side.upper()} para {symbol} retornou resposta vazia."
            logger.error(msg)
            send_telegram_alert(msg)
            return None

        filled = order.get("filled") or formatted_amount
        msg = f"🚀 Ordem de {side.upper()} executada para {symbol}: {filled} unidades."
        logger.info("%s (order_id=%s)", msg, order.get("id"))
        send_telegram_alert(msg)
        return order
    except Exception as e:
        msg = f"❌ Erro ao executar ordem de {side.upper()} para {symbol}: {e}"
        logger.error(msg)
        send_telegram_alert(msg)
        return None


def get_executed_price(exchange, order, symbol):
    """
    Extrai com segurança o preço médio de execução de uma ordem a mercado no CCXT.
    """
    if isinstance(order, dict):
        for field in ("average", "price"):
            val = order.get(field)
            if val is not None:
                try:
                    val_float = float(val)
                    if val_float > 0:
                        return val_float
                except (TypeError, ValueError):
                    pass

        cost = order.get("cost")
        filled = order.get("filled")
        if cost is not None and filled is not None:
            try:
                cost_float = float(cost)
                filled_float = float(filled)
                if cost_float > 0 and filled_float > 0:
                    return cost_float / filled_float
            except (TypeError, ValueError):
                pass

    return get_current_price(exchange, symbol)


def get_executed_amount(order, symbol, fallback_amount=0.0):
    """
    Calcula a quantidade líquida recebida após eventual desconto de taxa no próprio ativo base.
    """
    base_asset = symbol.split("/")[0] if "/" in symbol else symbol
    filled = 0.0

    if isinstance(order, dict):
        try:
            filled = float(order.get("filled") or 0.0)
        except (TypeError, ValueError):
            filled = 0.0

    if filled <= 0:
        filled = float(fallback_amount or 0.0)

    if not isinstance(order, dict) or filled <= 0:
        return max(filled, 0.0)

    fees_list = order.get("fees")
    if isinstance(fees_list, list) and fees_list:
        fee_entries = fees_list
    elif isinstance(order.get("fee"), dict):
        fee_entries = [order["fee"]]
    else:
        fee_entries = []

    base_fee_total = 0.0
    for fee in fee_entries:
        if not isinstance(fee, dict):
            continue
        if fee.get("currency") == base_asset and fee.get("cost") is not None:
            try:
                cost = float(fee["cost"])
                if cost > 0:
                    base_fee_total += cost
            except (TypeError, ValueError):
                pass

    net_amount = max(filled - base_fee_total, 0.0)
    if base_fee_total > 0:
        logger.info(
            "Taxa em %s descontada na compra de %s: bruto=%.8f, taxa=%.8f, líquido=%.8f",
            base_asset,
            symbol,
            filled,
            base_fee_total,
            net_amount,
        )
    return net_amount


def get_sellable_amount(exchange, symbol, recorded_amount):
    """
    Calcula a quantidade segura para venda limitada ao saldo livre real do ativo base,
    evitando erros de saldo insuficiente causados por taxas de corretagem.
    """
    base_asset = symbol.split("/")[0] if "/" in symbol else symbol
    free_balance = get_balance(exchange, base_asset)
    if free_balance <= 0:
        logger.warning("Saldo livre insuficiente de %s para vender %s (saldo=%.8f).", base_asset, symbol, free_balance)
        return 0.0

    target = min(float(recorded_amount), free_balance) if recorded_amount and recorded_amount > 0 else free_balance
    formatted = format_amount(exchange, symbol, target)

    if formatted > free_balance:
        # Proteção contra arredondamento para cima em relação ao saldo livre
        try:
            market = exchange.market(symbol) if hasattr(exchange, "market") and getattr(exchange, "markets", None) else {}
            precision = (market.get("precision") or {}).get("amount")
            if isinstance(precision, int) and precision >= 0:
                factor = 10 ** precision
                formatted = math.floor(free_balance * factor) / factor
            elif isinstance(precision, float) and precision > 0:
                formatted = math.floor(free_balance / precision) * precision
            else:
                formatted = free_balance
        except Exception:
            formatted = free_balance

    return formatted if formatted > 0 else 0.0


def get_balance(exchange, currency):
    """
    Verifica o saldo disponível para uma moeda específica (BRL, USDT, BTC, etc).
    """
    try:
        balance = exchange.fetch_balance()
        free_balances = balance.get("free", {}) if isinstance(balance, dict) else {}
        return float(free_balances.get(currency, 0.0) or 0.0)
    except Exception as e:
        logger.error("Erro ao buscar saldo de %s: %s", currency, e)
        return 0.0


def calculate_amount(exchange, symbol, brl_amount):
    """
    Calcula a quantidade de ativos a comprar com base em um valor em BRL,
    já ajustada pela precisão e validada contra os limites do mercado.
    """
    if brl_amount is None or brl_amount <= 0:
        logger.warning("Valor de compra inválido para %s: %s", symbol, brl_amount)
        return 0.0

    price = get_current_price(exchange, symbol)
    if price is None or price <= 0:
        logger.error("Preço inválido ao calcular quantidade para %s: %s", symbol, price)
        return 0.0

    raw_amount = brl_amount / price
    formatted_amount = format_amount(exchange, symbol, raw_amount)
    if not validate_order_limits(exchange, symbol, formatted_amount, price=price):
        return 0.0
    return formatted_amount


def get_current_price(exchange, symbol):
    """
    Busca o preço atual de um símbolo.
    """
    try:
        ticker = exchange.fetch_ticker(symbol)
        price = ticker.get("last") if isinstance(ticker, dict) else None
        if price is None:
            return None
        price_float = float(price)
        return price_float if price_float > 0 else None
    except Exception as e:
        logger.error("Erro ao buscar preço de %s: %s", symbol, e)
        return None
