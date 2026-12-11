param(
    [Parameter(Mandatory = $true)]
    [string]$Version,

    [Parameter(Mandatory = $true)]
    [int]$VersionCode,

    [string]$Notes = "Atualizacao do PlayDB Android v$Version"
)

$ErrorActionPreference = "Stop"

$proj = Split-Path -Parent $MyInvocation.MyCommand.Path
$signDir = "C:\Users\Angelo\.gemini\antigravity\scratch\playdb-signing"
$ks = Join-Path $signDir "playdb-release.jks"
$passFile = Join-Path $signDir "pass.txt"
$buildGradle = Join-Path $proj "android\app\build.gradle"
$distDir = Join-Path $proj "dist"

$env:JAVA_HOME = "C:\Users\Angelo\.jdks\huaplay-jdk-21"
$env:ANDROID_HOME = "C:\Users\Angelo\AppData\Local\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
$buildTools = Join-Path $env:ANDROID_HOME "build-tools\36.0.0"
$env:Path = "$env:JAVA_HOME\bin;$buildTools;$env:ANDROID_HOME\platform-tools;$env:Path"

$gradleText = Get-Content $buildGradle -Raw
$gradleText = $gradleText -replace 'versionCode\s+\d+', "versionCode $VersionCode"
$gradleText = $gradleText -replace 'versionName\s+"[^"]+"', "versionName `"$Version`""
Set-Content -Path $buildGradle -Value $gradleText -NoNewline

Push-Location $proj
try {
    npx cap sync android
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Push-Location (Join-Path $proj "android")
try {
    & .\gradlew.bat assembleRelease --no-daemon
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

New-Item -ItemType Directory -Force -Path $distDir | Out-Null
$unsignedApk = Join-Path $proj "android\app\build\outputs\apk\release\app-release-unsigned.apk"
$alignedApk  = Join-Path $distDir "PlayDB-$Version-aligned.apk"
$finalApk    = Join-Path $distDir "PlayDB-$Version.apk"

& (Join-Path $buildTools "zipalign.exe") -p -f 4 $unsignedApk $alignedApk
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& (Join-Path $buildTools "apksigner.bat") sign `
    --ks $ks `
    --ks-key-alias playdb `
    --ks-pass "file:$passFile" `
    --out $finalApk `
    $alignedApk
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Remove-Item $alignedApk -Force -ErrorAction SilentlyContinue

& (Join-Path $buildTools "apksigner.bat") verify --verbose $finalApk
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$credLines = "protocol=https`nhost=github.com`n`n" | git credential fill
$tokenLine = ($credLines -split "`n" | Where-Object { $_ -like "password=*" } | Select-Object -First 1)
if (-not $tokenLine) { throw "Credencial do GitHub nao encontrada no Git Credential Manager." }
$env:GH_TOKEN = $tokenLine.Substring("password=".Length).Trim()

try {
    gh release create "v$Version" $finalApk `
        --repo "AngeLZinS2/PlayDB" `
        --title "PlayDB Android v$Version" `
        --notes $Notes
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Remove-Item Env:GH_TOKEN -ErrorAction SilentlyContinue
}

Write-Output "Release v$Version publicada com sucesso: $finalApk"
