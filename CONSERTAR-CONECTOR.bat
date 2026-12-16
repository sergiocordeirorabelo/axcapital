@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Consertar conector - Profit IA
echo Fechando o app Claude (se estiver aberto)...
taskkill /IM claude.exe /F >nul 2>&1
timeout /t 2 >nul
echo.
py -3 diagnostico_conector.py --corrigir
if errorlevel 9009 python diagnostico_conector.py --corrigir
echo.
echo ==================================================
echo  Pronto. Agora abra o app Claude de novo e,
echo  numa conversa NOVA, peca a analise.
echo  Se nao funcionar, me avise: eu leio o relatorio
echo  diagnostico_conector.txt desta pasta.
echo ==================================================
pause
