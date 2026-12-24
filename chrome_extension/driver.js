(() => {
  let task = null, started = false, finished = false, lastPage = null, pending = Promise.resolve(), uploadError = null;
  const startedAt = Date.now();
  const STALL_MS = 60000;
  let progressAt = Date.now();
  const earlyCaptures = [];
  const message = data => chrome.runtime.sendMessage(data);
  async function done(error = null) {
    if (finished || !task) return;
    finished = true;
    await pending;
    const response = await message({type: 'DONE', error: error || uploadError});
    if (response?.error) console.error('일일 수집:', response.error);
  }
  window.addEventListener('message', event => {
    if (event.source !== window || event.origin !== location.origin || event.data?.source !== 'naver-daily-response-v1') return;
    const capture = event.data;
    if (!task) { earlyCaptures.push(capture); return; }
    acceptCapture(capture);
  });
  function acceptCapture(capture) {
    if (String(capture.request?.complexNumber) !== String(task.complex_id)) return;
    pending = pending.then(async () => {
      const response = await message({type: 'PAGE', capture});
      if (!response?.ok) throw new Error(response?.error || '페이지 저장 실패');
      lastPage = capture.data?.result;
      progressAt = Date.now();
      if (lastPage?.hasNextPage === false) await doneAfterUpload();
    }).catch(error => { uploadError = error.message; setTimeout(() => done(error.message), 0); });
  }
  // 현재 업로드 Promise 안에서 자신을 기다리지 않도록 종료를 다음 작업으로 넘긴다.
  function doneAfterUpload() { setTimeout(() => done(), 0); }
  function scrollList() {
    const cards = [...document.querySelectorAll('a[href*="/articles/"],button')]
      .filter(el => el.matches('a') || el.textContent.includes('매물목록 펼치기'));
    const containers = new Set();
    for (const card of cards) {
      let el = card.parentElement;
      while (el && el !== document.body) {
        if (el.scrollHeight > el.clientHeight + 50 && /auto|scroll/.test(getComputedStyle(el).overflowY)) {
          containers.add(el); break;
        }
        el = el.parentElement;
      }
    }
    for (const el of containers) el.scrollBy({top: 850, behavior: 'instant'});
    if (!containers.size) window.scrollBy({top: 700, behavior: 'instant'});
  }
  const timer = setInterval(async () => {
    try {
      if (finished) { clearInterval(timer); return; }
      if (!task) {
        const hello = await message({type: 'HELLO'});
        if (!hello?.active) return;
        task = hello;
        for (const capture of earlyCaptures.splice(0)) acceptCapture(capture);
      }
      if (Date.now() - startedAt > 240000) { await done('매물 목록 전체 수집 제한시간 초과'); return; }
      // 새 목록이 1분간 오지 않으면 4분을 채우지 않고 끝내 수집기가 한 번 다시 시도하게 한다.
      if (Date.now() - progressAt > STALL_MS) { await done('매물 목록 응답 정체'); return; }
      if (!started) {
        const tab = [...document.querySelectorAll('[role="tab"]')].find(el => el.textContent.trim() === '매물');
        if (!tab) {
          if (document.querySelector('a[href*="/articles/"]')) { started = true; scrollList(); }
          return;
        }
        started = true;
        tab.click();
      } else if (lastPage?.hasNextPage) {
        scrollList();
      }
    } catch (error) { await done(error.message); }
  }, 1100);
})();
