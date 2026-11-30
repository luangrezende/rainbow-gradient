@echo off
rem Sincroniza o motor Python, compila o desktop em pasta temporaria e so entao troca a versao em artifacts\app.
rem Se a compilacao falhar, a versao aberta continua como esta.
setlocal
cd /d "%~dp0"
where uv >nul 2>nul || (echo uv nao encontrado: https://docs.astral.sh/uv/ & exit /b 1)
uv sync --extra ml
if errorlevel 1 (
  if not exist ".venv\Scripts\rainbow-gradient.exe" exit /b 1
  echo Motor em uso ^(treino rodando?^): mantido o ambiente Python instalado.
)

set "DOTNET_CLI_USE_MSBUILD_SERVER=0"
set "BUILD=%~dp0artifacts\build-temp"
set "APP=%~dp0artifacts\app"
if exist "%BUILD%" rmdir /s /q "%BUILD%"
dotnet build "src\desktop\RainbowGradient.Desktop\RainbowGradient.Desktop.csproj" -c Release -nologo -v q -p:OutDir="%BUILD%\\" || (echo Build falhou: a versao aberta foi mantida. & exit /b 1)

tasklist /FI "IMAGENAME eq RainbowGradient.exe" /NH | find /I "RainbowGradient.exe" >nul
if not errorlevel 1 (
  echo Rainbow Gradient ja esta aberto: feche-o e rode de novo para trocar pela versao nova.
  exit /b 0
)
robocopy "%BUILD%" "%APP%" /MIR /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (echo Falha ao copiar para artifacts\app & exit /b 1)
start "" "%APP%\RainbowGradient.exe"
