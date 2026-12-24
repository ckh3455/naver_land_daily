async function refresh() { document.getElementById('status').textContent = (await chrome.storage.local.get('status')).status || '수집기 대기 중'; }
document.getElementById('poll').addEventListener('click', async () => { await chrome.runtime.sendMessage({type:'POLL'}); refresh(); });
refresh();
