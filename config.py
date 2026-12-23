import os
from dotenv import load_dotenv

# Carrega variáveis de ambiente do arquivo .env, se existir
load_dotenv()

# Configurações da Binance (Lendo de variáveis de ambiente por segurança)
BINANCE_API_KEY = os.getenv('BINANCE_API_KEY', '')
BINANCE_SECRET = os.getenv('BINANCE_SECRET', '')

# Configurações do Telegram (Lendo de variáveis de ambiente por segurança)
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID', '')

def _env_bool(name, default):
    val = os.getenv(name)
    if val is None or val == "":
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


# Configurações de Mercado
TIMEFRAME = os.getenv('TIMEFRAME', '1h')
SYMBOLS = ['BTC/BRL', 'ETH/BRL', 'SOL/BRL']

# Configurações de Trading
TRADING_ENABLED = _env_bool('TRADING_ENABLED', False)  # Alterar para True para habilitar ordens reais
PAPER_TRADING = _env_bool('PAPER_TRADING', True)       # Quando TRADING_ENABLED=False, simula entradas/SL/TP sem enviar ordens reais
PAPER_FEE_PCT = 0.001    # Taxa simulada por operação no paper trading (0.1% padrão Binance Spot)
BINANCE_TESTNET = _env_bool('BINANCE_TESTNET', True)   # Habilitar o modo TestNet (Sandbox) da Binance
BINANCE_PUBLIC_DATA_API = _env_bool('BINANCE_PUBLIC_DATA_API', True)  # Usa data-api.binance.vision (somente leitura) quando TRADING_ENABLED=False
BINANCE_PUBLIC_DATA_URL = 'https://data-api.binance.vision/api/v3'
BASE_CURRENCY = 'BRL'    # Moeda base para as operações
BRL_PER_TRADE = 100.0    # Valor em Reais para cada operação de compra

# Estratégia de Entrada e Saída
SIGNAL_MODE = os.getenv('SIGNAL_MODE', 'ANY').upper()  # ANY (RBR ou BoS), BOTH (RBR e BoS), RBR ou BOS
STOP_LOSS_PCT = 0.10     # 10% de stop loss
TAKE_PROFIT_PCT = 0.20   # 20% de take profit

# Configurações Operacionais
LOG_FILE = os.getenv('LOG_FILE', 'bottrader.log')
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
POSITIONS_FILE = os.getenv('POSITIONS_FILE', 'positions.json')
TELEGRAM_TIMEOUT = 10
