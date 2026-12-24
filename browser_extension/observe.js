// 사이트가 이미 받은 응답만 읽는다. 요청·쿠키·인증 헤더를 만들거나 변경하지 않는다.
(() => {
  const paths = new Set(['/front-api/v1/complex/article/list', '/front-api/v1/complex/villa/article/list']);
  function requestInfo(body) {
    try {
      const data = typeof body === 'string' ? JSON.parse(body) : null;
      if (!data || typeof data !== 'object') return null;
      return Object.fromEntries(['complexNumber', 'tradeTypes', 'pyeongTypes', 'dongNumbers', 'lastInfo', 'seed']
        .filter(key => key in data).map(key => [key, data[key]]));
    } catch { return null; }
  }
  function send(url, status, body, payload) {
    const parsed = new URL(url, location.href);
    if (parsed.origin !== location.origin || !paths.has(parsed.pathname)) return;
    window.postMessage({source: 'naver-daily-response-v1', path: parsed.pathname,
      status, request: requestInfo(body), data: payload}, location.origin);
  }
  const originalFetch = window.fetch;
  window.fetch = async function(input, init) {
    const response = await originalFetch.apply(this, arguments);
    try {
      const url = typeof input === 'string' ? input : input.url;
      if (paths.has(new URL(url, location.href).pathname)) {
        response.clone().json().then(data => send(url, response.status, init?.body, data)).catch(() => {});
      }
    } catch {}
    return response;
  };
  const open = XMLHttpRequest.prototype.open;
  const sendXHR = XMLHttpRequest.prototype.send;
  const urls = new WeakMap();
  XMLHttpRequest.prototype.open = function(method, url) {
    urls.set(this, url);
    return open.apply(this, arguments);
  };
  XMLHttpRequest.prototype.send = function(body) {
    const url = urls.get(this);
    try {
      if (paths.has(new URL(url, location.href).pathname)) {
        this.addEventListener('load', () => {
          try { send(url, this.status, body, this.responseType === 'json' ? this.response : JSON.parse(this.responseText)); }
          catch {}
        }, {once: true});
      }
    } catch {}
    return sendXHR.apply(this, arguments);
  };
})();
