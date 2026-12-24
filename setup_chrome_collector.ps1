# 네이버 수집 전용 크롬 설정 (PC마다 한 번 실행)
$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'chrome_extension'
if (!(Test-Path -LiteralPath (Join-Path $source 'manifest.json'))) { throw 'chrome_extension 폴더가 이 파일 옆에 없습니다. 압축을 모두 푼 뒤 실행하세요.' }
$chrome = @(
    (Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe'),
    (Join-Path ${env:ProgramFiles(x86)} 'Google\Chrome\Application\chrome.exe'),
    (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe')
) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (!$chrome) { throw '구글 크롬이 설치되어 있지 않습니다.' }

$base = Join-Path $env:LOCALAPPDATA 'NaverLandDaily'
$extension = Join-Path $base 'chrome_extension'
$userData = Join-Path $base 'ChromeProfile'
New-Item -ItemType Directory -Path $extension -Force | Out-Null
Copy-Item -Path (Join-Path $source '*') -Destination $extension -Recurse -Force

# 평소 크롬과 분리된 프로필. 다른 창에 가려져도 느려지지 않게 한다.
$chromeArgs = '--user-data-dir="' + $userData + '" --no-first-run --no-default-browser-check ' +
    '--disable-background-timer-throttling --disable-renderer-backgrounding ' +
    '--disable-backgrounding-occluded-windows --disable-features=CalculateNativeWinOcclusion'

# 윈도우 로그인 때 자동으로 켜지도록 시작프로그램에 바로가기를 둔다.
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) 'NaverLandDailyChrome.lnk'))
$link.TargetPath = $chrome
$link.Arguments = $chromeArgs
$link.Description = '네이버 부동산 수집 전용 크롬'
$link.Save()

# 평소 쓰는 크롬 바로가기도 로그인 때 함께 켠다(해당 바로가기가 있는 PC에서만).
$startup = [Environment]::GetFolderPath('Startup')
$personal = @(
    'D:\OneDrive\바탕 화면\kyuho - Chrome.lnk',
    (Join-Path ([Environment]::GetFolderPath('Desktop')) 'kyuho - Chrome.lnk')
) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if ($personal) {
    Copy-Item -LiteralPath $personal -Destination $startup -Force
    Write-Host "자동 실행 등록: $personal"
} else {
    Write-Warning 'kyuho - Chrome 바로가기를 찾지 못해 자동 실행에 넣지 않았습니다.'
}

Set-Clipboard -Value $extension
Start-Process -FilePath $chrome -ArgumentList ($chromeArgs + ' chrome://extensions')
Write-Host ''
Write-Host '수집용 크롬을 열었습니다. 그 창에서 한 번만 해 주세요.'
Write-Host ' 1. 주소창에 chrome://extensions 입력 후 Enter'
Write-Host ' 2. 오른쪽 위 [개발자 모드] 켜기'
Write-Host ' 3. [압축해제된 확장 프로그램 로드] 클릭'
Write-Host ' 4. 폴더 칸에 Ctrl+V 로 붙여넣고 [폴더 선택] (경로는 이미 복사되어 있습니다)'
Write-Host "    $extension"
Write-Host "확장 ID가 dnlbhdgepgkclgmpbjblfocpnpfdkpmg 이면 정상입니다."
