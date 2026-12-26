# 네이버 수집 전용 엣지 설정 (PC마다 한 번 실행)
$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'chrome_extension'
if (!(Test-Path -LiteralPath (Join-Path $source 'manifest.json'))) { throw 'chrome_extension 폴더가 이 파일 옆에 없습니다. 압축을 모두 푼 뒤 실행하세요.' }
$edge = @(
    (Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe'),
    (Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'),
    (Join-Path $env:LOCALAPPDATA 'Microsoft\Edge\Application\msedge.exe')
) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (!$edge) { throw '마이크로소프트 엣지가 설치되어 있지 않습니다.' }

$base = Join-Path $env:LOCALAPPDATA 'NaverLandDaily'
$extension = Join-Path $base 'chrome_extension'
$userData = Join-Path $base 'EdgeProfile'

# 이전 수집용 크롬을 정리한다. 수집 전용 프로필로 켜진 크롬만 닫으며 평소 쓰는 크롬은 건드리지 않는다.
$oldProfile = Join-Path $base 'ChromeProfile'
$oldLink = Join-Path ([Environment]::GetFolderPath('Startup')) 'NaverLandDailyChrome.lnk'
if (Test-Path -LiteralPath $oldLink) {
    Remove-Item -LiteralPath $oldLink
    Write-Host '수집용 크롬의 자동 실행을 해제했습니다.'
}
Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine.Contains($oldProfile) } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

New-Item -ItemType Directory -Path $extension -Force | Out-Null
Copy-Item -Path (Join-Path $source '*') -Destination $extension -Recurse -Force

# 평소 엣지와 분리된 프로필. 다른 창에 가려져도 느려지지 않게 한다.
$edgeArgs = '--user-data-dir="' + $userData + '" --no-first-run --no-default-browser-check ' +
    '--disable-background-timer-throttling --disable-renderer-backgrounding ' +
    '--disable-backgrounding-occluded-windows --disable-features=CalculateNativeWinOcclusion'

# 윈도우 로그인 때 자동으로 켜지도록 시작프로그램에 바로가기를 둔다.
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) 'NaverLandDailyEdge.lnk'))
$link.TargetPath = $edge
$link.Arguments = $edgeArgs
$link.Description = '네이버 부동산 수집 전용 엣지'
$link.Save()

Set-Clipboard -Value $extension
Start-Process -FilePath $edge -ArgumentList ($edgeArgs + ' edge://extensions')
Write-Host ''
Write-Host '수집용 엣지를 열었습니다. 그 창에서 한 번만 해 주세요.'
Write-Host ' 1. 주소창에 edge://extensions 입력 후 Enter'
Write-Host ' 2. 왼쪽 메뉴의 [개발자 모드] 켜기'
Write-Host ' 3. [압축 풀린 파일 로드] 클릭'
Write-Host ' 4. 폴더 칸에 Ctrl+V 로 붙여넣고 [폴더 선택] (경로는 이미 복사되어 있습니다)'
Write-Host "    $extension"
Write-Host "확장 ID가 dnlbhdgepgkclgmpbjblfocpnpfdkpmg 이면 정상입니다."
