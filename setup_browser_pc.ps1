param(
    [ValidatePattern('^[a-p]{32}$')]
    [string]$ExtensionId = 'mmljgocnhpgbdbfophocodcmlcdnfdkc',
    [switch]$ConfigureOnly
)
$ErrorActionPreference = 'Stop'
$extensionPath = Join-Path $PSScriptRoot 'browser_extension'
if (!(Test-Path -LiteralPath (Join-Path $extensionPath 'manifest.json'))) {
    throw 'browser_extension 폴더가 없습니다. 전체 저장소 폴더에서 실행하세요.'
}
$vivaldi = @(
    (Join-Path $env:LOCALAPPDATA 'Vivaldi\Application\vivaldi.exe'),
    (Join-Path $env:ProgramFiles 'Vivaldi\Application\vivaldi.exe')
) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (!$vivaldi) { throw 'Vivaldi가 설치되어 있지 않습니다.' }
$configDir = Join-Path $env:LOCALAPPDATA 'NaverLandDaily'
New-Item -ItemType Directory -Path $configDir -Force | Out-Null
$config = @{ extension_id=$ExtensionId; extension_path=$extensionPath }
[IO.File]::WriteAllText((Join-Path $configDir 'config.json'),
    ($config | ConvertTo-Json), (New-Object Text.UTF8Encoding($false)))
# 사용자가 Windows에 로그인하면 정상 Vivaldi를 실행합니다.
New-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' `
    -Name 'NaverLandDailyVivaldi' -Value ('"' + $vivaldi + '"') `
    -PropertyType String -Force | Out-Null
Write-Host "확장 폴더: $extensionPath"
Write-Host "설정한 확장 ID: $ExtensionId"
Write-Host 'Vivaldi 확장 관리에서 개발자 모드 > 압축해제된 확장 프로그램 로드로 위 폴더를 선택하세요.'
Write-Host '표시된 확장 ID가 다르면 이 스크립트를 -ExtensionId 실제ID 옵션으로 다시 실행하세요.'
Write-Host '기존 GitHub Windows Runner 서비스도 실행 중이어야 합니다.'
if (!$ConfigureOnly) {
    Start-Process -FilePath $vivaldi -ArgumentList 'vivaldi://extensions' -WindowStyle Hidden
}
