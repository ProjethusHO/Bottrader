# Bottrader

Este repositório contém o código-fonte de um robô de trading automatizado, desenvolvido para monitorar o mercado de criptomoedas e enviar alertas com base em padrões técnicos específicos. O Bottrader utiliza a biblioteca `ccxt` para interagir com a exchange Binance e `pandas` para análise de dados.

## Funcionalidades

*   **Conexão com Binance**: Utiliza a API da Binance para obter dados de mercado.
*   **Detecção de Padrões**: Implementa a detecção de padrões como Rally-Base-Rally (RBR) e Break of Structure (BoS).
*   **Alertas via Telegram**: Envia notificações em tempo real para um chat do Telegram quando padrões são detectados.
*   **Configurável**: Parâmetros como chaves de API, símbolos de trading e timeframe são facilmente configuráveis.

## Estrutura do Projeto

```
Bottrader/
├── main.py
├── config.py
├── trading.py
├── storage.py
├── logger.py
├── patterns.py
├── bos.py
├── telegram_alert.py
├── iniciar_bot.bat
├── .env.example
├── .gitignore
└── requirements.txt
```

*   `main.py`: O script principal que orquestra a coleta de dados, detecção de padrões, execução de ordens e envio de alertas.
*   `config.py`: Carrega variáveis de ambiente (`.env`) e centraliza parâmetros de mercado, estratégia e operação.
*   `trading.py`: Módulo responsável pela execução de ordens com validação de precisão/limites, cálculo de preço executado e saldo líquido na Binance.
*   `storage.py`: Persistência atômica das posições abertas em JSON (`positions.json`) para recuperação após reinícios.
*   `logger.py`: Logging estruturado para console e arquivo rotativo (`bottrader.log`).
*   `patterns.py`: Módulo com a lógica para detecção de padrões técnicos (RBR).
*   `bos.py`: Módulo com a lógica para detecção de Break of Structure (BoS).
*   `telegram_alert.py`: Módulo responsável por enviar mensagens para o Telegram com timeout configurável.
*   `iniciar_bot.bat`: Script auxiliar para iniciar o bot no Windows.
*   `.env.example`: Modelo de variáveis de ambiente para credenciais da Binance e do Telegram.
*   `requirements.txt`: Lista de dependências Python necessárias para o projeto.

## Configuração Segura (`.env` e GitHub Secrets)

Por motivos de segurança, o **Bottrader** lê suas credenciais da Binance e do Telegram de **variáveis de ambiente** (com suporte automático a arquivo `.env` via `python-dotenv`).

### No Ambiente Local (Desenvolvimento)
1. Copie o arquivo de exemplo `.env.example` para `.env`:
   ```bash
   cp .env.example .env
   ```
   *(No Windows: `copy .env.example .env`)*
2. Edite o arquivo `.env` (que é ignorado pelo Git) com suas credenciais:
   ```env
   BINANCE_API_KEY=sua_chave_aqui
   BINANCE_SECRET=seu_secret_aqui
   TELEGRAM_BOT_TOKEN=seu_bot_token_telegram
   TELEGRAM_CHAT_ID=seu_chat_id_telegram
   ```

### No GitHub (Produção/CI)
Vá em **Settings > Secrets and variables > Actions** e adicione:
- `BINANCE_API_KEY`
- `BINANCE_SECRET`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

## Modo TestNet (Sandbox)
O bot está configurado por padrão para rodar no modo **TestNet (Sandbox)** da Binance. Isso permite testar a estratégia sem usar dinheiro real.
Para desativar o TestNet e operar na conta real, altere no `config.py`:
```python
BINANCE_TESTNET = False
```

## Configuração Básica

1.  **Clonar o repositório**:
    ```bash
    git clone https://github.com/ProjethusHO/Bottrader.git
    cd Bottrader
    ```

2.  **Instalar dependências**:
    ```bash
    pip install -r requirements.txt
    ```

3.  **Configurar Símbolos e Moeda**:
    No `config.py`, você pode ajustar a moeda base e os pares de trading.
    ```python
    BASE_CURRENCY = 'BRL'
    SYMBOLS = ['BTC/BRL', 'ETH/BRL']
    ```

4.  **Configurar credenciais no `.env`**:
    Crie o arquivo `.env` a partir de `.env.example` e preencha as chaves da Binance e do Telegram.
    Para obter o `TELEGRAM_BOT_TOKEN`, converse com o BotFather no Telegram. Para obter o `TELEGRAM_CHAT_ID`, utilize o bot `@get_id_bot`.

## Execução no Windows (Recomendado)

Para facilitar o uso no Windows, utilize o arquivo `iniciar_bot.bat` após criar e preencher o seu arquivo `.env`.

1.  Dê um clique duplo em `iniciar_bot.bat`.
2.  O navegador abrirá uma tirinha do Python (via `antigravity`) e o robô começará a monitorar o mercado no terminal.

## Execução na Nuvem (100% Gratuito via GitHub Actions)

O repositório inclui o workflow `.github/workflows/bottrader.yml`, que executa `python main.py --once` automaticamente na nuvem a cada **15 minutos** (e também manualmente via aba **Actions → Bottrader Cloud Runner (Free) → Run workflow**):

*   Usa a API pública oficial de dados de mercado da Binance (`data-api.binance.vision`), funcionando sem bloqueio geográfico (`HTTP 451`) em modo **Paper Trading** + alertas.
*   Persiste o arquivo `positions.json` entre execuções via cache do GitHub Actions e salva `bottrader.log` / `positions.json` como artefatos por 7 dias.
*   Para receber alertas no Telegram, adicione os segredos `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID` em **Settings > Secrets and variables > Actions**.

## Execução Manual

Para iniciar o Bottrader manualmente em loop contínuo, execute:

```bash
python main.py
```

Para executar apenas um ciclo de verificação (modo serverless/cron):

```bash
python main.py --once
```

O robô avalia velas **fechadas** (`iloc[-2]`) para evitar falsos rompimentos e spam de alertas no Telegram.

### Modos de Operação (`config.py`)

*   **Paper Trading (Simulação — padrão)**: `TRADING_ENABLED = False` e `PAPER_TRADING = True`. Simula abertura/fechamento de posições com taxa (`PAPER_FEE_PCT`), Stop Loss e Take Profit sem enviar ordens reais à Binance.
*   **Somente Alertas**: `TRADING_ENABLED = False` e `PAPER_TRADING = False`. Envia no máximo um alerta por vela fechada com sinal.
*   **Trading Real / TestNet**: `TRADING_ENABLED = True` (use `BINANCE_TESTNET = True` para Sandbox antes de operar em produção).
*   **Confluência de Sinais (`SIGNAL_MODE`)**: `ANY` (`RBR` ou `BoS`), `BOTH` (`RBR` e `BoS`), `RBR` ou `BOS`.

## Testes Unitários

Para executar a suíte de testes unitários (estratégia RBR/BoS, anti-spam, paper trading, persistência e execução de ordens):

```bash
python -m unittest discover -s tests -v
```

## Contribuição

Contribuições são bem-vindas! Sinta-se à vontade para abrir issues para sugestões ou reportar bugs, e enviar pull requests com melhorias ou novas funcionalidades.

## Licença

Este projeto está licenciado sob a licença MIT. Veja o arquivo `LICENSE` para mais detalhes. (Nota: O arquivo LICENSE não está incluído neste repositório, mas pode ser adicionado se desejado.)
