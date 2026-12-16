@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Instalador - Profit IA
cls
echo ==================================================
echo            INSTALADOR - PROFIT IA
echo ==================================================
echo.

call :achar_python
if not defined PY goto sem_python

echo [1/3] Instalando os componentes. Pode levar alguns minutos...
%PY% -m pip install --upgrade pip >nul 2>&1
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto erro_pip
echo.
echo [2/3] Ligando o conector no app Claude...
%PY% configurar_claude.py
if errorlevel 1 goto erro_claude
echo.
echo [3/3] Criando o atalho "Profit IA" na Area de Trabalho...
%PY% criar_atalho.py --abrir
echo.
echo ==================================================
echo  PRONTO! O app Profit IA vai abrir agora.
echo.
echo  No app, clique em "Calibrar" com o Profit aberto e
echo  maximizado. Depois, feche o app Claude por completo,
echo  inclusive o icone perto do relogio, e abra de novo.
echo.
echo  Das proximas vezes, abra pelo atalho "Profit IA"
echo  na Area de Trabalho.
echo ==================================================
pause
exit /b

:sem_python
echo Python 3.10 ou mais novo nao encontrado. Tentando instalar sozinho...
echo.
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto python_manual
echo.
echo Python instalado. FECHE esta janela e de dois cliques
echo em INSTALAR.bat de novo para continuar.
pause
exit /b

:python_manual
echo.
echo Nao consegui instalar o Python sozinho. Vou abrir o site.
echo Baixe, instale e MARQUE a caixa "Add python.exe to PATH".
echo Depois de dois cliques em INSTALAR.bat de novo.
start "" https://www.python.org/downloads/
pause
exit /b

:erro_pip
echo.
echo ERRO ao instalar os componentes. Confira a internet e tente de novo.
echo Se repetir, mande um print desta janela.
pause
exit /b

:erro_claude
echo.
echo Nao achei o app Claude para desktop. Instale em claude.ai/download,
echo abra uma vez, feche e rode INSTALAR.bat de novo.
pause
exit /b

:achar_python
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1 && set "PY=py -3" && exit /b
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1 && set "PY=python"
exit /b
