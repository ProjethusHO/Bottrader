@echo off
TITLE Bottrader - @traderskybot
echo ==========================================
echo    INICIANDO BOTTRADER
echo ==========================================

:: Verificando se o arquivo .env existe
if not exist ".env" (
    echo [AVISO] Arquivo .env nao encontrado.
    echo Copie .env.example para .env e preencha suas chaves da Binance e do Telegram.
    echo Exemplo: copy .env.example .env
    echo.
)

:: Verificando se as dependencias estao instaladas
echo Verificando dependencias...
pip install -r requirements.txt

:: Iniciando o robo
echo.
echo O robo sera iniciado agora. Fique atento ao Telegram!
python main.py

pause
