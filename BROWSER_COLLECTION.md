# 수집 전용 크롬 (현재 방식)

- PC마다 `setup_chrome_collector.cmd`를 한 번 실행하고, 열린 크롬에 표시된 폴더를 확장으로 등록합니다.
- 크롬을 주 브라우저로 쓰는 PC(사무실)는 대신 `setup_edge_collector.cmd`를 실행합니다. 확장과 ID는 같아 워크플로우 설정은 그대로입니다. 한 PC에는 둘 중 하나만 설정합니다.
- 평소 크롬과 분리된 프로필(`%LOCALAPPDATA%\NaverLandDaily\ChromeProfile`)을 쓰며 로그인 때 자동으로 켜집니다.
- 확장 ID는 manifest의 key로 고정되어 두 PC가 같습니다. PC별 ID 설정이 필요 없습니다.
- 수집 창은 다른 창 뒤에 두어도 됩니다. 창을 닫으면 수집할 수 없습니다.
- `chrome_extension`을 고치면 설정 파일을 다시 실행하고 chrome://extensions에서 새로고침합니다.
- Actions에서 `test_only`를 켜고 실행하면 미성1차만 시험하고 시트에는 기록하지 않습니다.

아래는 이전 Vivaldi 방식의 기록입니다.

# 정상 Vivaldi를 이용한 일일 통계 수집

GitHub Actions는 시간을 관리하고, 켜져 있는 로컬 Windows Runner가 작업을 수행합니다.
Vivaldi 확장은 작업이 있을 때 수집용 탭을 열고 매물 탭과 스크롤을 조작합니다.
사이트가 이미 받은 응답만 로컬 연결기로 전달합니다. 쿠키·비밀번호·인증 헤더는 수집하지 않습니다.

확장 기능 위치: `browser_extension` 폴더. Vivaldi `vivaldi://extensions`에서
개발자 모드 → 압축해제된 확장 프로그램 로드 → 해당 폴더를 선택합니다.
확장 권한은 fin.land.naver.com 및 127.0.0.1:8769뿐입니다.

설치 후 로컬 한 단지 검증:

```powershell
$env:NAVER_COLLECTION_MODE='browser'
$env:PYTHONIOENCODING='utf-8'
python fin_land_smoke.py
```

Vivaldi가 열려 있으면 최대 1분 안에 확장이 작업을 읽습니다.
확장 팝업의 '수집 작업 확인'을 누르면 즉시 시작합니다.
완전한 단지 목록과 광고 목록이 확보된 경우에만 성공 처리합니다.
`browser_capture_output/날짜/실행번호/단지번호.json`에 원본 응답과 개별 광고를 저장합니다.
실패한 날짜를 0건으로 기록하거나 마지막 성공 데이터를 오늘 데이터로 재사용하지 않습니다.

매일 자동 실행 조건: PC 켜짐, Windows 로그인, Runner 실행, Vivaldi 실행, 확장 설치.
수집용 탭만 열고 닫으며 사용자가 열어 둔 다른 탭은 닫지 않습니다.
수집 도중 이 탭을 직접 조작하면 검증이 실패할 수 있습니다.
Runner가 서비스 계정으로 실행돼도 같은 PC의 로그인된 Vivaldi와 루프백 주소로 연결합니다.
시크릿 모드에서는 확장 기능을 따로 허용하지 않는 한 실행되지 않습니다.

제거: Vivaldi 확장 관리 화면에서 삭제하면 됩니다.
로컬 연결기는 통계 작업이 실행되는 동안에만 켜지고 루프백 주소에만 바인딩합니다.

운영 워크플로우는 [self-hosted, windows] 라벨로 집·사무실 중 온라인인 Runner 한 대에서 실행합니다.
같은 예약 작업이 두 PC에서 각각 실행되지는 않습니다. 둘 다 온라인이면 GitHub가 한 대를 배정합니다.
예약은 한국 시간 매일 오전 3시입니다. PC가 꺼져 있으면 실행기가 연결될 때까지 대기합니다(최대 24시간).
두 PC 모두 Windows 로그인과 Vivaldi 실행이 필요합니다. 화면 잠금 중에는 브라우저 동작이 느려질 수 있습니다.
2026-12-25 실제 Vivaldi 검증: 미성1차 목록 66개, 개별 광고 96건 전체 수집 성공.

## 사무실 PC 최초 연결

1. 동기화된 저장소 폴더에서 PowerShell로 `./setup_browser_pc.ps1`을 실행합니다.
2. 열린 Vivaldi 확장 관리에서 개발자 모드를 켜고 ‘압축해제된 확장 프로그램 로드’로 표시된 `browser_extension` 폴더를 선택합니다.
3. 확장 ID가 스크립트에 표시된 ID와 다르면 `./setup_browser_pc.ps1 -ExtensionId 표시된ID -ConfigureOnly`를 실행합니다.
4. GitHub 저장소의 기존 SPECIALONE Runner가 온라인인지 확인합니다.

설정 도구는 해당 PC의 LocalAppData/NaverLandDaily/config.json에 확장 ID를 저장하고,
현재 Windows 사용자의 로그인 시작 프로그램에 Vivaldi를 등록합니다. 비밀번호나 쿠키는 읽지 않습니다.
해당 저장소의 Runner 설치 폴더에도 naver_browser_config.json을 저장하므로 서비스 계정이 달라도 연결됩니다.
Runner 자동 탐색에 실패하면 `./setup_browser_pc.ps1 -RunnerPath 실제Runner폴더 -ConfigureOnly`로 지정합니다.
집 PC는 이미 연결했습니다. 사무실 PC는 오프라인이므로 최초 설치를 아직 확인하지 못했습니다.
원본 응답은 각 Runner 작업 폴더의 browser_capture_output에 저장됩니다.
확장 파일을 수정한 경우 실행 중인 수집이 끝난 뒤 Vivaldi 확장 관리에서 새로고침하세요.
수집 탭은 백그라운드 제한을 피하기 위해 앞으로 열립니다.
