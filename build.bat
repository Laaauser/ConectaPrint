@echo off
setlocal
cd /d "%~dp0"
echo.
echo  ============================================
echo   ConectaPrint - build
echo  ============================================
echo.

rem ---------- interpretador ----------
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto :sem_python

echo [info] interpretador: %PY%
%PY% --version
if errorlevel 1 goto :sem_python

rem ---------- dependencias ----------
%PY% -c "import customtkinter" 2>nul
if errorlevel 1 (
  echo [info] instalando customtkinter...
  %PY% -m pip install --disable-pip-version-check customtkinter
)

%PY% -c "import PyInstaller" 2>nul
if errorlevel 1 (
  echo [info] PyInstaller ausente - instalando...
  %PY% -m pip install --disable-pip-version-check pyinstaller
)

%PY% -c "import PyInstaller,sys;print('[info] PyInstaller',PyInstaller.__version__,'| Python',sys.version.split()[0])"
if errorlevel 1 goto :sem_pyinstaller

rem ---------- verificacao ----------
echo.
echo [1/3] verificando codigo
%PY% verificar.py
if errorlevel 1 (
  echo.
  echo [ERRO] A verificacao reprovou. Veja acima qual prova falhou.
  echo        Nada foi empacotado.
  pause
  exit /b 1
)

rem ---------- build ----------
echo.
echo [2/3] empacotando (log em build_log.txt)
if exist build_log.txt del /q build_log.txt

%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin --name ConectaPrint --hidden-import customtkinter --collect-all customtkinter app.py > build_log.txt 2>&1
set "RC=%ERRORLEVEL%"

if not "%RC%"=="0" (
  echo [aviso] tentativa 1 falhou ^(codigo %RC%^). Repetindo sem --collect-all...
  %PY% -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin --name ConectaPrint --hidden-import customtkinter app.py >> build_log.txt 2>&1
  set "RC=%ERRORLEVEL%"
)

if not "%RC%"=="0" goto :falhou

echo.
echo [3/3] pronto
echo.
echo   Executavel: %CD%\dist\ConectaPrint.exe
if exist dist\ConectaPrint.exe (
  for %%A in (dist\ConectaPrint.exe) do echo   Tamanho: %%~zA bytes   Data: %%~tA
) else (
  echo   [ATENCAO] o arquivo nao apareceu em dist\ - veja build_log.txt
)
echo.
pause
exit /b 0

:falhou
echo.
echo ============================================
echo  BUILD FALHOU (codigo %RC%^)
echo ============================================
echo Ultimas 30 linhas de build_log.txt:
echo --------------------------------------------
powershell -NoProfile -ExecutionPolicy Bypass -Command "if (Test-Path build_log.txt) { Get-Content build_log.txt -Tail 30 }"
echo --------------------------------------------
echo Log completo: %CD%\build_log.txt
echo.
pause
exit /b 1

:sem_python
echo.
echo [ERRO] Python nao encontrado no PATH.
echo        Instale de python.org marcando "Add python.exe to PATH".
echo.
pause
exit /b 1

:sem_pyinstaller
echo.
echo [ERRO] PyInstaller nao pode ser importado por %PY%.
echo        Tente:  %PY% -m pip install --upgrade pyinstaller
echo        Se a versao do Python for muito nova, use 3.12:
echo            py -3.12 -m pip install pyinstaller customtkinter
echo.
pause
exit /b 1
