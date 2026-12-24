param(
    [ValidatePattern('^[a-p]{32}$')]
    [string]$ExtensionId = 'mmljgocnhpgbdbfophocodcmlcdnfdkc',
    [switch]$ConfigureOnly,
    [string]$RunnerPath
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
# Runner 서비스 계정이 로그인 사용자와 달라도 같은 설정을 읽도록 설치 폴더에도 저장합니다.
$runnerCandidates = if ($RunnerPath) { @((Get-Item -LiteralPath $RunnerPath)) } else {
    @(foreach ($root in @('C:\', 'D:\', $env:USERPROFILE)) {
        Get-ChildItem -LiteralPath $root -Directory -Filter '*runner*' -ErrorAction SilentlyContinue
    })
}
$configuredRunners = 0
foreach ($candidate in $runnerCandidates) {
    $metadataPath = Join-Path $candidate.FullName '.runner'
    if (!(Test-Path -LiteralPath $metadataPath)) { continue }
    $metadata = Get-Content -LiteralPath $metadataPath -Raw | ConvertFrom-Json
    if ($metadata.gitHubUrl.TrimEnd('/') -ne 'https://github.com/ckh3455/naver_land_daily') { continue }
    [IO.File]::WriteAllText((Join-Path $candidate.FullName 'naver_browser_config.json'),
        ($config | ConvertTo-Json), (New-Object Text.UTF8Encoding($false)))
    Write-Host "Runner 연결 설정: $($candidate.FullName)"
    $configuredRunners++
}
if (!$configuredRunners) {
    Write-Warning 'Runner 설치 폴더를 찾지 못했습니다. -RunnerPath 실제Runner폴더 옵션으로 다시 실행하세요.'
}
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
