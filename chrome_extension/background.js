const BRIDGE = 'http://127.0.0.1:8769';
let busy = false;
async function status(text) { await chrome.storage.local.set({status: text, updated: new Date().toISOString()}); }
let timer = null;
function schedule(ms) { clearTimeout(timer); timer = setTimeout(poll, ms); }
async function openTab(url) {
  // 창에 초점을 주지 않으므로 사용 중인 다른 프로그램 앞으로 나오지 않는다.
  const [win] = await chrome.windows.getAll({windowTypes: ['normal']});
  if (win) return chrome.tabs.create({windowId: win.id, url, active: true});
  const created = await chrome.windows.create({url, focused: false});
  return created.tabs[0];
}
async function poll() {
  // 수집은 엣지에서만 한다. 크롬·비발디에 이 확장이 남아 있어도 작업을 받지 않는다.
  if (!navigator.userAgent.includes('Edg/')) { await status('이 브라우저에서는 수집하지 않습니다. 수집 전용 엣지를 사용하세요.'); return; }
  if (busy) return;
  busy = true;
  let connected = false;
  try {
    const response = await fetch(BRIDGE + '/task', {cache: 'no-store', headers: {'X-Naver-Extension': chrome.runtime.id}});
    if (!response.ok) throw new Error('수집 연결 오류 ' + response.status);
    const task = await response.json();
    connected = true;
    const current = (await chrome.storage.session.get('active')).active;
    if (!task.task_id) { if (!current) await status('다음 단지 작업을 기다리는 중'); return; }
    if (current?.task_id === task.task_id) return;
    await chrome.storage.session.set({active: {...task, tab_id: null}});
    // 제한시간을 넘긴 이전 수집 탭이 남아 있으면 정리한다.
    if (current?.tab_id) await chrome.tabs.remove(current.tab_id).catch(() => {});
    const tab = await openTab('https://fin.land.naver.com/complexes/' + task.complex_id);
    await chrome.storage.session.set({active: {...task, tab_id: tab.id}});
    await status(task.complex_name + ' 수집 중');
  } catch (error) {
    await status('대기 중: 실행 중인 수집 작업이 없습니다. (' + error.message + ')');
  } finally {
    busy = false;
    // 수집기가 켜져 있는 동안은 1분 알람을 기다리지 않고 로컬 연결만 짧게 확인한다.
    if (connected) schedule(1500);
  }
}
async function post(path, active, data) {
  const response = await fetch(BRIDGE + path, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Naver-Extension': chrome.runtime.id},
    body: JSON.stringify({run_id: active.run_id, task_id: active.task_id, token: active.token, ...data})});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || '수집기 오류 ' + response.status);
  return result;
}
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  (async () => {
    if (message.type === 'POLL') { await poll(); return {ok: true}; }
    const active = (await chrome.storage.session.get('active')).active;
    if (!active || active.tab_id !== sender.tab?.id) return {active: false};
    if (message.type === 'HELLO') return {active: true, complex_id: active.complex_id, task_id: active.task_id};
    if (message.type === 'PAGE') return await post('/page', active, {capture: message.capture});
    if (message.type === 'DONE') {
      const result = await post('/done', active, {error: message.error || null});
      await chrome.storage.session.remove('active');
      await status(message.error ? '수집 중단: ' + message.error : active.complex_name + ' 저장 완료');
      // 이 확장이 만든 수집용 탭만 닫는다.
      await chrome.tabs.remove(sender.tab.id);
      schedule(300);
      return result;
    }
    return {ok: false};
  })().then(reply).catch(error => reply({ok: false, error: error.message}));
  return true;
});
chrome.tabs.onRemoved.addListener(async tabId => {
  const active = (await chrome.storage.session.get('active')).active;
  if (!active || active.tab_id !== tabId) return;
  await chrome.storage.session.remove('active');
  await post('/done', active, {error: '수집 탭이 닫혔습니다.'}).catch(() => {});
});
async function ensureAlarm() {
  if (!await chrome.alarms.get('naver-daily-poll')) await chrome.alarms.create('naver-daily-poll', {periodInMinutes: 1});
}
chrome.runtime.onInstalled.addListener(async () => { await ensureAlarm(); await poll(); });
chrome.runtime.onStartup.addListener(async () => { await ensureAlarm(); await poll(); });
chrome.alarms.onAlarm.addListener(alarm => { if (alarm.name === 'naver-daily-poll') poll(); });
