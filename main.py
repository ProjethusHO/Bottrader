import argparse
import os
import time
from datetime import datetime
import ccxt
import pandas as pd
from config import (
    BASE_CURRENCY,
    BINANCE_API_KEY,
    BINANCE_PUBLIC_DATA_API,
    BINANCE_PUBLIC_DATA_URL,
    BINANCE_SECRET,
    BINANCE_TESTNET,
    BRL_PER_TRADE,
    PAPER_FEE_PCT,
    PAPER_TRADING,
    POSITIONS_FILE,
    SIGNAL_MODE,
    STOP_LOSS_PCT,
    SYMBOLS,
    TAKE_PROFIT_PCT,
    TIMEFRAME,
    TRADING_ENABLED,
)
from bos import detect_bos
from logger import get_logger, setup_logging
from patterns import is_rbr
from storage import default_position, load_positions, save_positions
from telegram_alert import send_telegram_alert
from trading import (
    calculate_amount,
    create_market_order,
    get_balance,
    get_current_price,
    get_executed_amount,
    get_executed_price,
    get_sellable_amount,
)

logger = get_logger("main")


def create_exchange():
    """
    Inicializa a conexão com a Binance e carrega metadados de mercado.
    Em modo somente leitura / paper trading (`TRADING_ENABLED=False`), usa o endpoint
    público oficial de dados de mercado (`data-api.binance.vision`) quando habilitado.
    """
    use_public_data = (not TRADING_ENABLED) and BINANCE_PUBLIC_DATA_API

    config_dict = {'enableRateLimit': True}
    if not use_public_data:
        config_dict['apiKey'] = BINANCE_API_KEY
        config_dict['secret'] = BINANCE_SECRET

    exchange = ccxt.binance(config_dict)

    if use_public_data:
        if hasattr(exchange, "urls") and isinstance(exchange.urls.get("api"), dict):
            exchange.urls["api"]["public"] = BINANCE_PUBLIC_DATA_URL
            exchange.urls["api"]["sapi"] = BINANCE_PUBLIC_DATA_URL
        if hasattr(exchange, "options") and isinstance(exchange.options, dict):
            exchange.options["fetchMarkets"] = ["spot"]
        logger.info("Usando API pública de dados da Binance (%s)", BINANCE_PUBLIC_DATA_URL)
    elif BINANCE_TESTNET:
        exchange.set_sandbox_mode(True)
        logger.warning("OPERANDO EM MODO TESTNET (SANDBOX)")

    try:
        if hasattr(exchange, "load_markets"):
            exchange.load_markets()
    except Exception as e:
        logger.warning("Não foi possível carregar mercados na inicialização: %s", e)

    return exchange


def get_ohlcv(exchange, symbol):
    """
    Busca as velas de preço da Binance.
    """
    candles = exchange.fetch_ohlcv(symbol, timeframe=TIMEFRAME, limit=50)
    df = pd.DataFrame(candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    return df


def get_last_closed_candle_id(df):
    """
    Retorna um identificador estável da última vela fechada (`iloc[-2]`) para evitar alertas duplicados.
    """
    if df is None or len(df) < 2:
        return None
    try:
        return str(df['timestamp'].iloc[-2])
    except Exception:
        return None


def evaluate_buy_signal(df, signal_mode=SIGNAL_MODE):
    """
    Avalia os detectores de entrada (RBR e BoS) conforme `signal_mode`.
    Retorna `(disparou: bool, motivos: list[str])`.
    """
    mode = str(signal_mode or 'ANY').upper()
    rbr_hit = is_rbr(df)
    bos_hit = detect_bos(df)

    reasons = []
    if rbr_hit:
        reasons.append("RBR")
    if bos_hit:
        reasons.append("BoS")

    if mode == 'BOTH':
        return (rbr_hit and bos_hit), reasons
    if mode == 'RBR':
        return rbr_hit, (["RBR"] if rbr_hit else [])
    if mode == 'BOS':
        return bos_hit, (["BoS"] if bos_hit else [])
    return (rbr_hit or bos_hit), reasons


def close_position(exchange, positions, symbol, reason, profit_pct, current_price=None, positions_file=POSITIONS_FILE):
    """
    Executa a venda de saída (Stop Loss ou Take Profit) e só fecha a posição
    se a ordem na exchange for confirmada com sucesso (ou em modo paper trading).
    """
    position = positions[symbol]
    is_paper = bool(position.get('paper', False))
    prefix = "🧪 [PAPER] " if is_paper else ""

    if reason == "STOP_LOSS":
        msg = f"{prefix}🛑 STOP LOSS atingido em {symbol}! Perda: {profit_pct * 100:.2f}%"
    else:
        msg = f"{prefix}🎯 TAKE PROFIT atingido em {symbol}! Lucro: {profit_pct * 100:.2f}%"

    if is_paper and current_price and position.get('amount', 0.0) > 0:
        exit_value = position['amount'] * current_price * (1.0 - PAPER_FEE_PCT)
        entry_value = position['amount'] * position['entry_price']
        pnl_brl = exit_value - entry_value
        msg += f" (P/L simulado: R$ {pnl_brl:+.2f})"

    logger.info(msg)
    send_telegram_alert(msg)

    if TRADING_ENABLED and not is_paper:
        recorded_amount = position['amount']
        sell_amount = get_sellable_amount(exchange, symbol, recorded_amount)
        if sell_amount <= 0:
            err = (
                f"⚠️ Falha ao fechar {symbol} ({reason}): quantidade vendável indisponível "
                f"(registrado={recorded_amount}). Posição mantida ativa para nova tentativa."
            )
            logger.error(err)
            send_telegram_alert(err)
            return False

        sell_order = create_market_order(exchange, symbol, 'sell', sell_amount)
        if not sell_order:
            err = (
                f"⚠️ Ordem de VENDA falhou para {symbol} ({reason}). "
                "Posição mantida ativa para nova tentativa no próximo ciclo."
            )
            logger.error(err)
            send_telegram_alert(err)
            return False

    last_candle = position.get('last_signal_candle')
    positions[symbol] = default_position(last_signal_candle=last_candle)
    save_positions(positions, filepath=positions_file)
    logger.info("Posição encerrada e persistida para %s (%s, paper=%s).", symbol, reason, is_paper)
    return True


def process_symbol(exchange, positions, symbol, positions_file=POSITIONS_FILE):
    """
    Executa um ciclo de verificação de entrada ou monitoramento de saída para um símbolo.
    """
    position = positions[symbol]

    # 1. Lógica de Compra (Se não houver posição aberta para este símbolo)
    if not position['active']:
        if symbol not in SYMBOLS:
            return

        df = get_ohlcv(exchange, symbol)
        candle_id = get_last_closed_candle_id(df)
        if candle_id is not None and position.get('last_signal_candle') == candle_id:
            logger.debug("Vela fechada %s já avaliada com sinal para %s; evitando spam.", candle_id, symbol)
            return

        matched, reasons = evaluate_buy_signal(df, signal_mode=SIGNAL_MODE)
        if matched:
            position['last_signal_candle'] = candle_id
            save_positions(positions, filepath=positions_file)

            reason_str = " + ".join(reasons)
            mode_tag = "" if TRADING_ENABLED else (" [PAPER]" if PAPER_TRADING else " [ALERTA]")
            msg = (
                f"🔍{mode_tag} Sinal de COMPRA ({reason_str}) em {symbol} ({TIMEFRAME}) "
                f"- {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            )
            logger.info(msg)
            send_telegram_alert(msg)

            if TRADING_ENABLED:
                # Verificar saldo na moeda base (BRL)
                base_balance = get_balance(exchange, BASE_CURRENCY)
                if base_balance >= BRL_PER_TRADE:
                    amount_to_buy = calculate_amount(exchange, symbol, BRL_PER_TRADE)
                    if amount_to_buy <= 0:
                        logger.warning(
                            "Compra ignorada para %s: quantidade calculada inválida ou abaixo do mínimo.",
                            symbol,
                        )
                        return

                    order = create_market_order(exchange, symbol, 'buy', amount_to_buy)
                    if order:
                        filled_amount = get_executed_amount(order, symbol, fallback_amount=amount_to_buy)
                        entry_price = get_executed_price(exchange, order, symbol)
                        if (entry_price is None or entry_price <= 0) and filled_amount > 0:
                            entry_price = BRL_PER_TRADE / filled_amount
                            logger.warning(
                                "Preço executado indisponível na resposta da ordem de %s; estimado em %.2f.",
                                symbol,
                                entry_price,
                            )

                        if entry_price is None or entry_price <= 0 or filled_amount <= 0:
                            err = (
                                f"⚠️ Ordem de compra executada em {symbol}, mas dados de preço/quantidade "
                                f"são inválidos (price={entry_price}, amount={filled_amount}). Verifique na Binance!"
                            )
                            logger.error(err)
                            send_telegram_alert(err)
                            return

                        positions[symbol] = {
                            'active': True,
                            'entry_price': float(entry_price),
                            'amount': float(filled_amount),
                            'opened_at': datetime.now().isoformat(timespec='seconds'),
                            'paper': False,
                            'last_signal_candle': candle_id,
                        }
                        save_positions(positions, filepath=positions_file)

                        msg_buy = (
                            f"✅ Posição aberta em {symbol} a R$ {entry_price:.2f} "
                            f"(qtd líquida: {filled_amount:.8f})"
                        )
                        logger.info(msg_buy)
                        send_telegram_alert(msg_buy)
                else:
                    msg_error = f"⚠️ Saldo insuficiente para comprar {symbol}. Saldo: R$ {base_balance:.2f}"
                    logger.warning(msg_error)
                    send_telegram_alert(msg_error)

            elif PAPER_TRADING:
                entry_price = get_current_price(exchange, symbol)
                if (entry_price is None or entry_price <= 0) and df is not None and len(df) >= 2:
                    entry_price = float(df['close'].iloc[-2])

                if entry_price is None or entry_price <= 0:
                    logger.warning("[PAPER] Preço indisponível para abrir posição simulada em %s.", symbol)
                    return

                simulated_amount = (BRL_PER_TRADE / entry_price) * (1.0 - PAPER_FEE_PCT)
                positions[symbol] = {
                    'active': True,
                    'entry_price': float(entry_price),
                    'amount': float(simulated_amount),
                    'opened_at': datetime.now().isoformat(timespec='seconds'),
                    'paper': True,
                    'last_signal_candle': candle_id,
                }
                save_positions(positions, filepath=positions_file)

                msg_paper = (
                    f"🧪 [PAPER] Posição simulada aberta em {symbol} a R$ {entry_price:.2f} "
                    f"(qtd líquida: {simulated_amount:.8f})"
                )
                logger.info(msg_paper)
                send_telegram_alert(msg_paper)
        else:
            last_close = float(df['close'].iloc[-2]) if df is not None and len(df) >= 2 else None
            if last_close is not None:
                logger.info(
                    "Sem sinal em %s | último fechamento (%s): R$ %.2f",
                    symbol,
                    candle_id or TIMEFRAME,
                    last_close,
                )

    # 2. Lógica de Monitoramento e Saída (Stop Loss e Take Profit)
    else:
        entry_price = position.get('entry_price', 0.0)
        if not entry_price or entry_price <= 0:
            logger.error("Posição ativa em %s com entry_price inválido (%s); ignorando cálculo de P/L.", symbol, entry_price)
            return

        current_price = get_current_price(exchange, symbol)
        if current_price is None:
            return

        profit_pct = (current_price - entry_price) / entry_price
        logger.info(
            "Monitorando %s (paper=%s): entrada=R$ %.2f, atual=R$ %.2f, P/L=%.2f%%",
            symbol,
            position.get('paper', False),
            entry_price,
            current_price,
            profit_pct * 100,
        )

        # Verificar Stop Loss
        if profit_pct <= -STOP_LOSS_PCT:
            close_position(
                exchange,
                positions,
                symbol,
                "STOP_LOSS",
                profit_pct,
                current_price=current_price,
                positions_file=positions_file,
            )

        # Verificar Take Profit
        elif profit_pct >= TAKE_PROFIT_PCT:
            close_position(
                exchange,
                positions,
                symbol,
                "TAKE_PROFIT",
                profit_pct,
                current_price=current_price,
                positions_file=positions_file,
            )


def run_cycle(exchange, positions, positions_file=POSITIONS_FILE):
    """
    Executa um ciclo completo de verificação em todos os símbolos monitorados.
    """
    for symbol in list(positions.keys()):
        try:
            process_symbol(exchange, positions, symbol, positions_file=positions_file)
        except Exception as e:
            logger.exception("Erro ao processar %s: %s", symbol, e)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Bottrader - Robô de monitoramento e trading de criptomoedas.")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Executa apenas um ciclo de verificação e encerra (ideal para GitHub Actions / cron).",
    )
    parser.add_argument(
        "--no-antigravity",
        action="store_true",
        help="Não abre o easter egg do navegador (import antigravity).",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    setup_logging()

    is_headless = args.once or args.no_antigravity or bool(os.getenv("CI"))
    if not is_headless:
        import antigravity  # noqa: F401

    binance = create_exchange()
    positions = load_positions(SYMBOLS, filepath=POSITIONS_FILE)

    mode_desc = "TRADING REAL/TESTNET" if TRADING_ENABLED else ("PAPER TRADING (SIMULAÇÃO)" if PAPER_TRADING else "SOMENTE ALERTAS")
    logger.info("--- Bottrader Iniciado (Modo %s | %s) ---", BASE_CURRENCY, mode_desc)
    logger.info("Símbolos: %s | Estratégia: %s | Timeframe: %s", SYMBOLS, SIGNAL_MODE, TIMEFRAME)
    logger.info("Stop Loss: %.1f%% | Take Profit: %.1f%%", STOP_LOSS_PCT * 100, TAKE_PROFIT_PCT * 100)
    logger.info("Arquivo de posições: %s", POSITIONS_FILE)

    if args.once:
        run_cycle(binance, positions, positions_file=POSITIONS_FILE)
        save_positions(positions, filepath=POSITIONS_FILE)
        logger.info("Ciclo único (--once) concluído com sucesso.")
        return

    try:
        while True:
            run_cycle(binance, positions, positions_file=POSITIONS_FILE)
            time.sleep(60)
    except KeyboardInterrupt:
        logger.info("Bottrader encerrado pelo usuário (KeyboardInterrupt).")


if __name__ == "__main__":
    main()
