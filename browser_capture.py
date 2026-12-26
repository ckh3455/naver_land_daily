"""정상 브라우저 확장이 읽은 페이지를 검증하고 기존 통계 파이프라인에 전달한다."""
import asyncio
import hmac
import json
import os
import re
import secrets
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fin_land import AccessDenied, FinLandError, collect_pages, unpack_page

PORT = 8769
PATHS = {'/front-api/v1/complex/article/list', '/front-api/v1/complex/villa/article/list'}


class BrowserCaptureUnavailable(RuntimeError):
    """브라우저 연결 실패는 다른 단지로 넘어가며 반복하지 않는다."""


def validate_capture(capture, complex_id):
    if not isinstance(capture, dict) or capture.get('path') not in PATHS:
        raise FinLandError('허용되지 않은 응답 경로')
    if capture.get('status') in (403, 429):
        raise AccessDenied(f"네이버 목록 HTTP {capture['status']}")
    if capture.get('status') != 200:
        raise FinLandError(f"목록 응답 HTTP {capture.get('status')}")
    request = capture.get('request')
    if not isinstance(request, dict) or str(request.get('complexNumber')) != str(complex_id):
        raise FinLandError('요청 단지 불일치')
    for field in ('tradeTypes', 'pyeongTypes', 'dongNumbers'):
        if request.get(field) != []:
            raise FinLandError(f'전체 매물 수집 조건 불일치: {field}')
    if not isinstance(request.get('lastInfo'), list):
        raise FinLandError('요청 커서 누락')
    result, _ = unpack_page(capture.get('data'))
    for item in result['list']:
        if str(item['representativeArticleInfo'].get('complexNumber')) != str(complex_id):
            raise FinLandError('응답 단지 불일치')
    return capture


async def validate_captured_pages(captures, complex_id, name):
    pages = {}
    for capture in captures:
        validate_capture(capture, complex_id)
        key = json.dumps(capture['request']['lastInfo'], sort_keys=True)
        # 같은 커서를 받은 경우 마지막 정상 응답을 사용한다.
        pages[key] = capture
    async def fetch(body):
        key = json.dumps(body['lastInfo'], sort_keys=True)
        if key not in pages:
            raise FinLandError('화면 수집 중 페이지 누락')
        capture = pages[key]
        if body['lastInfo'] and capture['request'].get('seed') != body.get('seed'):
            raise FinLandError('화면 페이지 정렬 seed 불일치')
        return capture['data']
    return await collect_pages(fetch, complex_id, name)


class BrowserCaptureSession:
    def __init__(self, *, timeout=None, output_dir=None, port=PORT):
        self.timeout = timeout or int(os.getenv('BROWSER_CAPTURE_TIMEOUT', '420'))
        self.output_dir = Path(output_dir or os.getenv('BROWSER_CAPTURE_DIR', 'browser_capture_output'))
        self.port = port
        self.run_id = secrets.token_hex(12)
        self.token = secrets.token_urlsafe(32)
        self.task = None
        self.lock = threading.RLock()
        self.server = self.thread = None
        self.sheet_write_started = False

    async def __aenter__(self):
        self.loop = asyncio.get_running_loop()
        session = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def allowed_origin(self):
                origin = self.headers.get('Origin', '')
                extension_id = os.getenv('NAVER_CAPTURE_EXTENSION_ID', 'dnlbhdgepgkclgmpbjblfocpnpfdkpmg')
                expected = 'chrome-extension://' + extension_id
                if origin == expected:
                    return origin
                # Chromium 확장 워커의 권한 있는 요청에는 Origin이 생략될 수 있다.
                if not origin and self.headers.get('X-Naver-Extension') == extension_id:
                    return expected
                return None

            def respond(self, status, payload):
                self.send_response(status)
                origin = self.allowed_origin()
                if origin:
                    self.send_header('Access-Control-Allow-Origin', origin)
                    self.send_header('Vary', 'Origin')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps(payload, ensure_ascii=False).encode('utf-8'))

            def do_OPTIONS(self):
                if not self.allowed_origin():
                    self.respond(403, {'error': '확장 기능에서만 연결할 수 있습니다.'})
                    return
                self.send_response(204)
                self.send_header('Access-Control-Allow-Origin', self.allowed_origin())
                self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
                self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Naver-Extension')
                self.end_headers()

            def do_GET(self):
                if self.path == '/health':
                    self.respond(200, {'ok': True, 'service': 'naver-daily-capture'})
                    return
                if self.path != '/task' or not self.allowed_origin():
                    self.respond(403, {'error': '허용되지 않은 접근'})
                    return
                with session.lock:
                    task = session.task
                    self.respond(200, {} if task is None else {
                        'run_id': session.run_id, 'task_id': task['id'], 'token': session.token,
                        'complex_id': task['complex_id'], 'complex_name': task['name']})

            def do_POST(self):
                if not self.allowed_origin() or self.path not in ('/page', '/done'):
                    self.respond(403, {'error': '허용되지 않은 접근'})
                    return
                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    if length <= 0 or length > 32 * 1024 * 1024:
                        raise ValueError('허용되지 않은 요청 크기')
                    data = json.loads(self.rfile.read(length))
                    with session.lock:
                        task = session.task
                        if (not task or data.get('run_id') != session.run_id
                                or data.get('task_id') != task['id']
                                or not hmac.compare_digest(str(data.get('token', '')), session.token)):
                            self.respond(403, {'error': '수집 작업 인증 실패'})
                            return
                        if self.path == '/page':
                            capture = data.get('capture')
                            # 응답 원본은 실패 분석에도 필요하다. 인증 헤더/쿠키는 받지 않는다.
                            sanitized = {key: capture.get(key) for key in ('path', 'status', 'request', 'data')} if isinstance(capture, dict) else {}
                            task['captures'].append(sanitized)
                            validate_capture(sanitized, task['complex_id'])
                            self.respond(200, {'ok': True})
                        else:
                            error = data.get('error')
                            try:
                                if error:
                                    # 네이버가 거절한 응답이 있으면 재시도 없이 전체를 중단한다.
                                    for item in task['captures']:
                                        try:
                                            validate_capture(item, task['complex_id'])
                                        except AccessDenied:
                                            raise
                                        except FinLandError:
                                            pass
                                    raise FinLandError(str(error))
                                properties = asyncio.run(validate_captured_pages(task['captures'], task['complex_id'], task['name']))
                                if not properties:
                                    raise FinLandError('수집 결과 0건')
                                session.save(task, properties, None)
                                session.loop.call_soon_threadsafe(session.resolve, task['future'], properties, None)
                            except Exception as exc:
                                session.save(task, [], str(exc))
                                session.loop.call_soon_threadsafe(session.resolve, task['future'], None, exc)
                            session.task = None
                            self.respond(200, {'ok': True})
                except Exception as exc:
                    self.respond(400, {'ok': False, 'error': str(exc)})

        self.server = ThreadingHTTPServer(('127.0.0.1', self.port), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        print(f'정상 브라우저 수집 연결 대기: 127.0.0.1:{self.server.server_port}', flush=True)
        return self

    def resolve(self, future, result, error):
        if not future.done():
            if error:
                future.set_exception(error)
            else:
                future.set_result(result)

    def save(self, task, properties, error):
        folder = self.output_dir / datetime.now().strftime('%Y-%m-%d') / self.run_id
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (task['complex_id'] + '.json')
        payload = {'source': 'browser-page-response', 'complex_id': task['complex_id'],
                   'complex_name': task['name'], 'collected_at': datetime.now().isoformat(),
                   'status': 'error' if error else 'success', 'error': error,
                   'property_count': len(properties), 'properties': properties,
                   'captures': task['captures']}
        temporary = path.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        temporary.replace(path)

    async def collect(self, complex_id, complex_name, collect_brokers=False):
        try:
            return await self._collect_once(complex_id, complex_name)
        except AccessDenied:
            raise
        except FinLandError as exc:
            # 네이버가 거절한 경우가 아닌 화면 정체·탭 닫힘만 한 번 다시 시도한다.
            print(f'{complex_name} 1회 재시도: {exc}', flush=True)
            await asyncio.sleep(3)
            return await self._collect_once(complex_id, complex_name)

    async def _collect_once(self, complex_id, complex_name):
        if not re.fullmatch(r'\d+', str(complex_id)):
            raise ValueError('잘못된 단지 번호')
        future = self.loop.create_future()
        task = {'id': secrets.token_hex(12), 'complex_id': str(complex_id), 'name': complex_name,
                'future': future, 'captures': []}
        with self.lock:
            self.task = task
        print(f'엣지 수집 대기: {complex_name} ({complex_id})', flush=True)
        try:
            return await asyncio.wait_for(future, self.timeout)
        except asyncio.TimeoutError as exc:
            self.save(task, [], '정상 브라우저 수집 시간 초과: 확장 기능과 브라우저 실행 상태를 확인하세요.')
            raise BrowserCaptureUnavailable('수집용 엣지 시간 초과. 엣지 창과 수집 확장 기능이 필요합니다.') from exc
        finally:
            with self.lock:
                if self.task is task:
                    self.task = None

    async def __aexit__(self, *args):
        if self.server:
            await asyncio.to_thread(self.server.shutdown)
            self.server.server_close()
        if self.thread:
            self.thread.join(timeout=2)


def collection_session():
    if os.getenv('NAVER_COLLECTION_MODE') == 'browser':
        return BrowserCaptureSession()
    from fin_land import FinLandSession
    return FinLandSession(channel=os.getenv('FIN_BROWSER_CHANNEL') or None)
