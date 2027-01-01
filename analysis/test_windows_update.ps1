# Runs exclusively against two local mock executables. Never uses an Android device.
$ErrorActionPreference = 'Stop'
$folder = Join-Path ([IO.Path]::GetTempPath()) ('G75 simulated test ' + [guid]::NewGuid())
$null = New-Item -ItemType Directory -Path $folder
Push-Location $folder
try {
    $mock = @'
using System;
using System.Text;
class Program {
    static int Main(string[] args) {
        var s=Environment.GetEnvironmentVariable("SIM_SLOT");
        var fault=Environment.GetEnvironmentVariable("SIM_FAULT");
        var cmd=String.Join(" ",args);
        var boot=Environment.GetEnvironmentVariable("SIM_DIGEST");
        if(cmd=="get-state") Console.WriteLine("device");
        else if(cmd=="shell getprop ro.product.device") Console.WriteLine("sorap");
        else if(cmd=="shell getprop ro.boot.hardware.sku") Console.WriteLine(fault=="sku"?"XT0000-0":"XT2437-1");
        else if(cmd=="shell getprop ro.build.display.id") Console.WriteLine(fault=="ota"?"other":"W1UQ36H.73-38");
        else if(cmd=="shell getprop ro.build.version.release") Console.WriteLine("16");
        else if(cmd=="shell getprop ro.build.version.security_patch") Console.WriteLine("2026-04-01");
        else if(cmd=="shell getprop ro.boot.slot_suffix") Console.WriteLine("_"+s);
        else if(cmd=="shell getenforce") Console.WriteLine("Enforcing");
        else if(cmd=="shell uname -r") Console.WriteLine("6.6.87-android15-8-lab-4k");
        else if(cmd=="shell su -c 'id -u'") Console.WriteLine(fault=="su"?"2000":"0");
        else if(cmd=="shell su -c 'sha256sum /dev/block/by-name/init_boot_"+s+"'")
            Console.WriteLine((fault=="init"?"bad":"7746e1b3746360975563767f3af657ef47eaa4ab0eeb9c359cc38be94399b340")+"  init_boot_"+s);
        else if(cmd=="shell su -c 'sha256sum /dev/block/by-name/boot_"+s+"'")
            Console.WriteLine((fault=="boot"?"bad":boot)+"  boot_"+s);
        else if(cmd=="exec-out su -c cat /dev/block/by-name/boot_"+s) {
            var data=new byte[]{0,1,2,3,10,13,26,128,255};
            Console.OpenStandardOutput().Write(data,0,fault=="truncated"?3:data.Length);
        } else if(cmd=="devices") {
            Console.WriteLine("mock\tfastboot");
            if(fault=="multi") Console.WriteLine("second\tfastboot");
        } else if(cmd=="getvar product") Console.Error.WriteLine(fault=="product"?"product: other":"product: sorap");
        else if(cmd=="getvar current-slot") Console.Error.WriteLine("current-slot: "+s);
        else {System.IO.File.AppendAllText("unexpected-command.txt",cmd+"\n");return 1;}
        return 0;
    }
}
'@
    Add-Type -TypeDefinition $mock -Language CSharp -OutputAssembly "$folder\adb.exe" -OutputType ConsoleApplication
    Copy-Item .\adb.exe .\fastboot.exe
    [IO.File]::WriteAllBytes("$folder\source.bin",[byte[]](0,1,2,3,10,13,26,128,255))
    $env:SIM_DIGEST=(Get-FileHash .\source.bin).Hash.ToLower()
    $original='c7e9d4f752a804c81107cb1c057fa7f5f8abec3a7bd2a5e98fe682575bf07160'
    $files=@('01-CONFERIR.cmd','02-BOOTLOADER.cmd','conferir-pacote.cmd','LEIA-ME.txt','VALIDACAO.json','boot-g75-v3.5.0.img','KernelSU_Next_v3.5.0_33808-release.apk','KernelSU_Next_v3.4.2_33355-release.apk')
    $lines=foreach($name in $files) {
        if ($name.EndsWith('.cmd')) {
            $code=(Get-Content -LiteralPath "$PSScriptRoot\..\update\$name") -join "`r`n"
            [IO.File]::WriteAllText("$folder\$name",$code.Replace($original,$env:SIM_DIGEST)+"`r`n",[Text.Encoding]::ASCII)
        } else { Set-Content -LiteralPath $name -Value $name -Encoding ASCII }
        ((Get-FileHash -LiteralPath $name).Hash.ToLower()+'  '+$name)
    }
    $lines | Set-Content SHA256SUMS.txt -Encoding ASCII
    function Test-CommandResult([string]$scriptName, [string]$mode, [string]$fault, [string]$expected, [bool]$ok) {
        $env:SIM_FAULT=$fault
        $result = if ($mode) { & ".\$scriptName.cmd" $mode } else { & ".\$scriptName.cmd" }
        $code=$LASTEXITCODE
        $output = $result -join "`n"
        Write-Host "Test $scriptName $mode slot=$env:SIM_SLOT fault=$fault exit=$code"
        if ((($code -eq 0) -ne $ok) -or (-not $output.Contains($expected)) -or (Test-Path unexpected-command.txt)) {
            if (Test-Path unexpected-command.txt) { Get-Content unexpected-command.txt | Write-Host }
            throw "Unexpected result, expected $expected. Received $output"
        }
    }
    $env:SIM_SLOT='a'
    foreach($fault in @('sku','ota','init','boot','su','truncated')) {
        Test-CommandResult '01-CONFERIR' '' $fault 'PARE' $false
        if (Test-Path boot-v3.4.2-a.img) { throw 'Unverified backup accepted' }
    }
    $env:SIM_SLOT='x'
    Test-CommandResult '01-CONFERIR' '' '' 'Slot nao identificado' $false
    foreach($slot in @('a','b')){
        $env:SIM_SLOT=$slot
        Test-CommandResult '02-BOOTLOADER' '' '' 'Backup ausente' $false
        Test-CommandResult '01-CONFERIR' '' '' "CONFERENCIA_OK   slot=$slot" $true
        Test-CommandResult '01-CONFERIR' '' '' "CONFERENCIA_OK   slot=$slot" $true
        Test-CommandResult '02-BOOTLOADER' '' 'multi' 'PARE' $false
        Test-CommandResult '02-BOOTLOADER' '' 'product' 'PARE' $false
        Test-CommandResult '02-BOOTLOADER' '' '' 'fastboot.exe boot boot-g75-v3.5.0.img' $true
        Test-CommandResult '02-BOOTLOADER' 'gravar' '' "fastboot.exe flash boot_$slot boot-g75-v3.5.0.img" $true
        Test-CommandResult '02-BOOTLOADER' 'voltar' '' "fastboot.exe flash boot_$slot boot-v3.4.2-$slot.img" $true
    }
    Set-Content boot-v3.4.2-b.img 'damaged'
    $before=(Get-FileHash boot-v3.4.2-b.img).Hash
    Test-CommandResult '01-CONFERIR' '' '' 'PARE' $false
    if ((Get-FileHash boot-v3.4.2-b.img).Hash -ne $before) {throw 'Backup overwritten'}
    Test-CommandResult '02-BOOTLOADER' 'voltar' '' 'PARE' $false
    $env:SIM_SLOT='a'
    Set-Content boot-g75-v3.5.0.img 'bad'
    Test-CommandResult '02-BOOTLOADER' 'gravar' '' 'SHA-256 incorreto' $false
    Test-CommandResult '01-CONFERIR' '' '' 'SHA-256 incorreto' $false
    $lines[0..3] | Set-Content SHA256SUMS.txt -Encoding ASCII
    Test-CommandResult '01-CONFERIR' '' '' 'Manifesto incompleto' $false
    # Recovery depends only on the verified previous boot.
    Test-CommandResult '02-BOOTLOADER' 'voltar' '' 'fastboot.exe flash boot_a boot-v3.4.2-a.img' $true
    Write-Host 'All simulated checks passed. No device was used.'
} finally {
    Pop-Location
    Remove-Item -LiteralPath $folder -Force -Recurse
}
