@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; try { $pending=@('01-CONFERIR.cmd','02-BOOTLOADER.cmd','conferir-pacote.cmd','LEIA-ME.txt','VALIDACAO.json','boot-g75-v3.5.0.img','KernelSU_Next_v3.5.0_33808-release.apk','KernelSU_Next_v3.4.2_33355-release.apk'); foreach($line in Get-Content -LiteralPath 'SHA256SUMS.txt'){ if($line -cnotmatch '^([a-f0-9]{64})  ([A-Za-z0-9_.-]+)$'){throw 'Manifesto invalido'}; $hash=$Matches[1]; $name=$Matches[2]; if($pending -cnotcontains $name){throw 'Entrada inesperada'}; if((Get-FileHash -Algorithm SHA256 -LiteralPath $name).Hash -ne $hash){throw ('SHA-256 incorreto em '+$name)}; $pending=@($pending | Where-Object {$_ -cne $name}) }; if($pending.Count -ne 0){throw 'Manifesto incompleto'}; Write-Host 'ARQUIVOS_CONFERIDOS'; exit 0 } catch { Write-Host ('PARE. '+$_.Exception.Message); exit 1 }"
exit /b %errorlevel%
