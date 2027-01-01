@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
echo Moto G75 XT2437-1  /  KernelSU Next 3.5.0
echo Somente leitura no celular. O backup fica aqui no computador.
echo.
call conferir-pacote.cmd
if errorlevel 1 exit /b 1
if not exist adb.exe goto :tools
if not exist fastboot.exe goto :tools
adb.exe get-state 2>nul | findstr /x /l /c:"device" >nul
if errorlevel 1 goto :usb
call :expect "getprop ro.product.device" "sorap" || exit /b 1
call :expect "getprop ro.boot.hardware.sku" "XT2437-1" || exit /b 1
call :expect "getprop ro.build.display.id" "W1UQ36H.73-38" || exit /b 1
call :expect "getprop ro.build.version.release" "16" || exit /b 1
call :expect "getprop ro.build.version.security_patch" "2026-04-01" || exit /b 1
call :expect "uname -r" "6.6.87-android15-8-lab-4k" || exit /b 1
call :expect "getenforce" "Enforcing" || exit /b 1
set "SLOT="
adb.exe shell getprop ro.boot.slot_suffix | findstr /x /l /c:"_a" >nul && set "SLOT=a"
adb.exe shell getprop ro.boot.slot_suffix | findstr /x /l /c:"_b" >nul && set "SLOT=b"
if not defined SLOT goto :slot
echo Slot ativo no Android = %SLOT%
echo Se solicitado, autorize Shell no Manager do KernelSU Next.
adb.exe shell "su -c 'id -u'" | findstr /x /l /c:"0" >nul
if errorlevel 1 goto :root
adb.exe shell "su -c 'sha256sum /dev/block/by-name/init_boot_%SLOT%'" | findstr /b /l /c:"7746e1b3746360975563767f3af657ef47eaa4ab0eeb9c359cc38be94399b340 " >nul
if errorlevel 1 goto :init
adb.exe shell "su -c 'sha256sum /dev/block/by-name/boot_%SLOT%'" | findstr /b /l /c:"c7e9d4f752a804c81107cb1c057fa7f5f8abec3a7bd2a5e98fe682575bf07160 " >nul
if errorlevel 1 goto :boot
set "BACKUP=boot-v3.4.2-%SLOT%.img"
if exist "%BACKUP%" goto :check
echo Copiando boot_%SLOT% para o computador, aguarde...
set "G75TMP=leitura-%RANDOM%-%RANDOM%.tmp"
if exist "%G75TMP%" goto :backup_error
adb.exe exec-out su -c "cat /dev/block/by-name/boot_%SLOT%" > "%G75TMP%"
if errorlevel 1 goto :backup_error
call :verify "%G75TMP%" || goto :backup_error
ren "%G75TMP%" "%BACKUP%" || goto :backup_error
:check
call :verify "%BACKUP%" || goto :backup_error
call :expect "getprop ro.boot.slot_suffix" "_%SLOT%" || exit /b 1
echo.
echo CONFERENCIA_OK   slot=%SLOT%   backup=%BACKUP%
echo Guarde o backup tambem fora desta pasta. Leia LEIA-ME.txt antes do teste.
echo Nenhuma particao foi gravada. O celular nao foi reiniciado.
exit /b 0
:expect
adb.exe shell %~1 | findstr /x /l /c:"%~2" >nul
if errorlevel 1 (
  echo PARE. %~1 nao retornou %~2.
  exit /b 1
)
exit /b 0
:verify
set "G75CHECK=%~1"
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if ((Get-FileHash -Algorithm SHA256 -LiteralPath $env:G75CHECK).Hash -ne 'c7e9d4f752a804c81107cb1c057fa7f5f8abec3a7bd2a5e98fe682575bf07160') {exit 1}"
exit /b %errorlevel%
:slot
echo PARE. Slot nao identificado.
exit /b 1
:usb
echo PARE. Conecte apenas o Moto G75 e autorize a depuracao USB.
exit /b 1
:tools
echo PARE. Extraia o pacote completo ao lado de adb.exe e fastboot.exe.
exit /b 1
:root
echo PARE. Falha na leitura com root. Verifique a permissao do Shell no Manager.
exit /b 1
:init
echo PARE. Leitura de init_boot falhou ou a imagem mudou. Nao a substitua.
exit /b 1
:boot
echo PARE. O boot ativo nao foi confirmado como a v3.4.2 conhecida.
exit /b 1
:backup_error
echo PARE. Nao foi possivel confirmar uma copia integra do boot. Nenhum flash autorizado.
exit /b 1
