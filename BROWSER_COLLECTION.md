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

운영 워크플로우는 [self-hosted, windows, home] 라벨의 규호의홈PC 한 대에 고정합니다. SPECIALONE 실행기는 이 작업을 받지 않습니다. 예약은 한국 시간 매일 오전 3시입니다.
2026-12-25 실제 Vivaldi 검증: 미성1차 목록 66개, 개별 광고 96건 전체 수집 성공.
