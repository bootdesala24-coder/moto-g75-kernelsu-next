@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
echo Conferencia no bootloader. Este arquivo so exibe comandos.
if not exist fastboot.exe goto :device
set "COUNT=0"
for /f "tokens=1,2" %%A in ('fastboot.exe devices') do if /i "%%B"=="fastboot" set /a COUNT+=1 >nul
if not "%COUNT%"=="1" goto :device
fastboot.exe getvar product 2>&1 | findstr /i /r /c:"product: *sorap *$" >nul
if errorlevel 1 goto :device
set "SLOT="
fastboot.exe getvar current-slot 2>&1 | findstr /i /r /c:"current-slot: *a *$" >nul && set "SLOT=a"
fastboot.exe getvar current-slot 2>&1 | findstr /i /r /c:"current-slot: *b *$" >nul && set "SLOT=b"
if not defined SLOT goto :device
set "BACKUP=boot-v3.4.2-%SLOT%.img"
if not exist "%BACKUP%" goto :backup_error
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if ((Get-FileHash -Algorithm SHA256 -LiteralPath $env:BACKUP).Hash -ne 'c7e9d4f752a804c81107cb1c057fa7f5f8abec3a7bd2a5e98fe682575bf07160') {exit 1}"
if errorlevel 1 goto :backup_error
echo Slot ativo = %SLOT%. Copia v3.4.2 verificada.
if /i "%~1"=="voltar" goto :rollback
call conferir-pacote.cmd
if errorlevel 1 exit /b 1
if /i "%~1"=="gravar" goto :install
echo Confira o slot da etapa 01 e o aviso de bootloader desbloqueado.
echo Para o TESTE TEMPORARIO, execute voce mesmo no CMD:
echo fastboot.exe boot boot-g75-v3.5.0.img
echo Se o comando falhar ou o aparelho nao iniciar, pare. Nao grave a imagem.
exit /b 0
:install
echo Somente depois do teste aprovado, mesmo aparelho, firmware e slot da etapa 01.
echo Para instalar, execute voce mesmo no CMD:
echo fastboot.exe flash boot_%SLOT% boot-g75-v3.5.0.img
echo Apenas se o flash terminar com OKAY, execute fastboot.exe reboot
exit /b 0
:rollback
echo Confira se %SLOT% foi o slot atualizado. Se for outro, pare.
echo Para restaurar o boot anterior, execute voce mesmo no CMD:
echo fastboot.exe flash boot_%SLOT% %BACKUP%
echo Apenas se o flash terminar com OKAY, execute fastboot.exe reboot
exit /b 0
:device
echo PARE. Confira o driver, o modo bootloader, o produto sorap e o slot ativo.
echo Conecte somente o Moto G75. Nao prossiga com identificacao diferente.
exit /b 1
:backup_error
echo PARE. Backup ausente ou diferente para o slot %SLOT%. Confira o slot da etapa 01.
exit /b 1
