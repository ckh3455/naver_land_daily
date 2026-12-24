const BRIDGE = 'http://127.0.0.1:8769';
let busy = false;
async function status(text) { await chrome.storage.local.set({status: text, updated: new Date().toISOString()}); }
async function poll() {
  if (busy) return;
  busy = true;
  try {
    const response = await fetch(BRIDGE + '/task', {cache: 'no-store', headers: {'X-Naver-Extension': chrome.runtime.id}});
    if (!response.ok) throw new Error('수집 연결 오류 ' + response.status);
    const task = await response.json();
    if (!task.task_id) { await status('대기 중: 실행할 통계 수집 작업이 없습니다.'); return; }
    const current = (await chrome.storage.session.get('active')).active;
    if (current?.task_id === task.task_id) return;
    await chrome.storage.session.set({active: {...task, tab_id: null}});
    const tab = await chrome.tabs.create({url: 'https://fin.land.naver.com/complexes/' + task.complex_id, active: false});
    await chrome.storage.session.set({active: {...task, tab_id: tab.id}});
    await status(task.complex_name + ' 수집 중');
  } catch (error) {
    await status('로컬 수집기 대기: ' + error.message);
  } finally { busy = false; }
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
      setTimeout(poll, 1200);
      return result;
    }
    return {ok: false};
  })().then(reply).catch(error => reply({ok: false, error: error.message}));
  return true;
});
chrome.runtime.onInstalled.addListener(async () => {
  await chrome.alarms.create('naver-daily-poll', {periodInMinutes: 1});
  await status('설치 완료. 로컬 수집기의 작업을 기다립니다.');
  await poll();
});
chrome.runtime.onStartup.addListener(poll);
chrome.alarms.onAlarm.addListener(alarm => { if (alarm.name === 'naver-daily-poll') poll(); });
