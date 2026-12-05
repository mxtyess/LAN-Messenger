/* No CDN, telemetry, framework or persistent cache of private messages. */
(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const store = {get(k) {try {return localStorage.getItem(k);} catch {return null;}}, set(k,v) {try {localStorage.setItem(k,v);} catch {}}};
  function uuid() {return '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, c => (Number(c) ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> Number(c) / 4).toString(16));}
  const theme = store.get('lan-theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.documentElement.dataset.theme = theme;
  $('#theme-toggle')?.addEventListener('click', () => {const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = next; store.set('lan-theme', next);});
  let toastTimer;
  function toast(text) {$('#toast').textContent = text; $('#toast').classList.add('visible'); clearTimeout(toastTimer); toastTimer = setTimeout(() => $('#toast').classList.remove('visible'), 3600);}
  const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value;
  function resizeViewport() {document.documentElement.style.setProperty('--app-height', `${window.visualViewport?.height || window.innerHeight}px`); document.documentElement.style.setProperty('--app-top', `${window.visualViewport?.offsetTop || 0}px`);}
  window.visualViewport?.addEventListener('resize', resizeViewport);
  window.visualViewport?.addEventListener('scroll', resizeViewport);
  window.addEventListener('resize', resizeViewport); resizeViewport();
  $('#menu-toggle')?.addEventListener('click', () => $('#sidebar').classList.toggle('open'));
  $('#conversation')?.addEventListener('click', () => $('#sidebar').classList.remove('open'));
  $('#close-preview')?.addEventListener('click', () => $('#preview-dialog').close());
  $('#preview-dialog')?.addEventListener('click', e => {if (e.target.id === 'preview-dialog') e.target.close();});
  document.addEventListener('click', async e => {
    const preview = e.target.closest('[data-preview]');
    if (preview) {$('#preview-image').src = preview.dataset.preview; $('#preview-download').href = preview.dataset.download; $('#preview-dialog').showModal(); return;}
    const action = e.target.closest('[data-forward],[data-unpublish]');
    if (!action || action.disabled) return;
    const unpublish = action.hasAttribute('data-unpublish');
    if (unpublish && !confirm('从云盘撤下这个文件？普通用户将无法继续下载，原聊天附件会保留。')) return;
    action.disabled = true;
    try {
      const response = await fetch(action.dataset.forward || action.dataset.unpublish, {method:'POST', headers:{'X-CSRFToken':csrfToken}});
      if (response.redirected && response.url.includes('/accounts/login/')) {location.href = '/accounts/login/'; return;}
      if (!response.ok) {let data; try {data = await response.json();} catch {} throw new Error(data?.error || '操作失败，请检查权限或刷新重试');}
      toast(unpublish ? '已从云盘撤下' : '已转发到云盘，普通用户可以下载');
      if (!unpublish) {action.textContent = '✓ 已转发到云盘'; action.removeAttribute('data-forward');}
      htmx.trigger(document.body,'refresh');
    } catch (error) {toast(error.message); action.disabled = false;}
  });
  if ($('.drive-page')) {
    const etags = new Map();
    document.body.addEventListener('htmx:configRequest', e => {e.detail.headers['X-CSRFToken'] = csrfToken; if (e.detail.elt.id === 'drive-feed') {const tag = etags.get(e.detail.elt.getAttribute('hx-get')); if (tag) e.detail.headers['If-None-Match'] = tag;}});
    document.body.addEventListener('htmx:afterRequest', e => {if (e.detail.elt.id === 'drive-feed') {const tag = e.detail.xhr.getResponseHeader('ETag'); if (tag) etags.set(e.detail.elt.getAttribute('hx-get'),tag); $('#connection-status').textContent = e.detail.successful ? '云盘文件已同步' : '连接中断 · 稍后重试';}});
    document.body.addEventListener('htmx:beforeOnLoad', e => {if (e.detail.xhr.responseURL.includes('/accounts/login/')) {e.preventDefault(); location.href='/accounts/login/';}});
    $('#drive-clear').addEventListener('click', () => {$('#drive-filters [name=q]').value=''; htmx.trigger($('#drive-filters'),'submit');});
    let timer;
    function scheduleDrivePoll() {clearTimeout(timer); timer=setTimeout(() => {if (!$('#preview-dialog').open) htmx.trigger($('#drive-feed'),'poll'); scheduleDrivePoll();},document.hidden ? 30000 : 10000);}
    document.addEventListener('visibilitychange',scheduleDrivePoll); scheduleDrivePoll();
  }
  const composer = $('#composer');
  if (!composer) return;
  const csrf = composer.querySelector('[name=csrfmiddlewaretoken]').value;
  let deviceId = store.get('lan-device-id');
  if (!deviceId) {deviceId = uuid(); store.set('lan-device-id', deviceId);}
  const queue = [];
  let busy = false, cancelled = false, currentXHR = null;
  const text = $('#message-text'), conversation = $('#conversation');
  const limit = Number($('.app-shell').dataset.maxUpload);
  const bottom = () => {conversation.scrollTop = conversation.scrollHeight;};
  bottom();
  let filterRequest = false;
  function refresh() {htmx.trigger(document.body, 'refresh'); htmx.trigger(document.body, 'archives-refresh');}
  const etags = new Map();
  document.body.addEventListener('htmx:configRequest', e => {e.detail.headers['X-CSRFToken'] = csrf; if (e.detail.elt.id === 'feed') {const tag = etags.get(e.detail.elt.getAttribute('hx-get')); if (tag) e.detail.headers['If-None-Match'] = tag;}});
  let oldTop = 0, wasBottom = true;
  document.body.addEventListener('htmx:beforeRequest', e => {if (e.detail.elt.id === 'filters') filterRequest = true;});
  document.body.addEventListener('htmx:beforeSwap', e => {if (e.detail.target.id === 'feed') {oldTop = conversation.scrollTop; wasBottom = conversation.scrollHeight - conversation.scrollTop - conversation.clientHeight < 90;}});
  document.body.addEventListener('htmx:afterSwap', e => {
    if (e.detail.target.id === 'feed') {if (filterRequest) {bottom(); filterRequest = false;} else if (wasBottom) bottom(); else conversation.scrollTop = oldTop;}
  });
  document.body.addEventListener('htmx:responseError', e => {if (e.detail.xhr.status === 401 || e.detail.xhr.status === 403) toast('登录或安全令牌已过期，请刷新页面'); else toast('同步失败，请检查服务器连接');});
  document.body.addEventListener('htmx:beforeOnLoad', e => {if (e.detail.xhr.responseURL.includes('/accounts/login/')) {e.preventDefault(); location.href = '/accounts/login/';}});
  let pollTimer;
  function schedulePoll() {clearTimeout(pollTimer); pollTimer = setTimeout(() => {const feed = $('#feed'); if (feed && !busy && !$('#preview-dialog').open) htmx.trigger(feed, 'poll'); schedulePoll();}, document.hidden ? 30000 : 3000);}
  document.addEventListener('visibilitychange', schedulePoll); schedulePoll();
  document.body.addEventListener('htmx:afterRequest', e => {if (e.detail.elt.id === 'feed') {const tag = e.detail.xhr.getResponseHeader('ETag'); if (tag) etags.set(e.detail.elt.getAttribute('hx-get'), tag); $('#connection-status').textContent = e.detail.successful ? (document.hidden ? '后台同步 · 每 30 秒更新' : '设备间同步 · 每 3 秒更新') : '连接中断 · 稍后重试';}});
  $('#filters').addEventListener('submit', () => $('#sidebar').classList.remove('open'));
  $('#clear-filters').addEventListener('click', () => {$('#filters [name=q]').value = ''; $('#filters [name=date]').value = ''; htmx.trigger($('#filters'), 'submit');});
  function renderQueue() {
    $('#file-queue').replaceChildren();
    queue.forEach((item, i) => {const chip = document.createElement('div'); chip.className = 'queue-item'; const label = document.createElement('span'); label.textContent = item.file.name; const remove = document.createElement('button'); remove.textContent = '×'; remove.type = 'button'; remove.disabled = busy; remove.setAttribute('aria-label', `移除 ${item.file.name}`); remove.addEventListener('click', () => {queue.splice(i, 1); renderQueue();}); chip.append(label, remove); $('#file-queue').append(chip);});
  }
  function addFiles(files) {if (busy) {toast('请等待当前上传完成'); return;} for (const file of files) {if (file.size > limit) {toast(`${file.name} 超过单文件大小限制`); continue;} queue.push({file, id:uuid()});} renderQueue();}
  [['#attach-button','#file-input'],['#photo-button','#photo-input'],['#camera-button','#camera-input']].forEach(([b,i]) => {$(b).addEventListener('click', () => $(i).click()); $(i).addEventListener('change', e => {addFiles(e.target.files); e.target.value = '';});});
  document.addEventListener('paste', e => {const files = Array.from(e.clipboardData?.files || []); if (files.length) {e.preventDefault(); addFiles(files);}});
  let dragDepth = 0;
  document.addEventListener('dragenter', e => {if (e.dataTransfer.types.includes('Files')) {e.preventDefault(); dragDepth++; $('#drop-overlay').hidden = false;}});
  document.addEventListener('dragover', e => {if (e.dataTransfer.types.includes('Files')) e.preventDefault();});
  document.addEventListener('dragleave', () => {if (--dragDepth <= 0) {dragDepth=0; $('#drop-overlay').hidden = true;}});
  document.addEventListener('drop', e => {if (e.dataTransfer.files.length) {e.preventDefault(); addFiles(e.dataTransfer.files);} dragDepth=0; $('#drop-overlay').hidden = true;});
  text.addEventListener('keydown', e => {if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {e.preventDefault(); composer.requestSubmit();}});
  text.addEventListener('input', () => {text.style.height = 'auto'; text.style.height = `${Math.min(text.scrollHeight,150)}px`; pendingTextId = null;});
  function upload(form, label) {return new Promise((resolve, reject) => {const xhr = new XMLHttpRequest(); currentXHR = xhr; xhr.open('POST', composer.action); xhr.setRequestHeader('X-CSRFToken', csrf); xhr.setRequestHeader('X-Device-Id', deviceId); xhr.timeout = 60 * 60 * 1000; xhr.upload.onprogress = e => {if (e.lengthComputable) {const value = Math.round(e.loaded / e.total * 100); $('#upload-progress').value = value; $('#upload-label').textContent = `${label} · ${value === 100 ? '正在保存…' : value+'%'}`;}}; xhr.onload = () => {let data; try {data = JSON.parse(xhr.responseText);} catch {reject(new Error(xhr.status === 403 ? '安全令牌过期，请刷新页面' : '服务器返回异常，请检查连接')); return;} if (xhr.status >= 200 && xhr.status < 300) resolve(data); else reject(new Error(data.error || '发送失败'));}; xhr.onerror = () => reject(new Error('连接中断，文件仍保留在队列中，可重试')); xhr.ontimeout = () => reject(new Error('上传超时，请重试')); xhr.onabort = () => reject(new Error('已取消；服务器已接收的消息可能仍会保存，请刷新确认')); xhr.send(form);});}
  let pendingTextId = null;
  composer.addEventListener('submit', async e => {
    e.preventDefault(); if (busy || (!text.value.trim() && !queue.length)) return;
    busy = true; cancelled = false; $('#send-button').disabled = true; text.disabled = true; $('#upload-status').hidden = false; renderQueue();
    try {
      if (text.value.trim()) {pendingTextId ||= uuid(); const form = new FormData(); form.set('text', text.value); form.set('request_id', pendingTextId); await upload(form, '文字'); text.value = ''; pendingTextId = null; text.style.height = 'auto'; refresh();}
      while (queue.length && !cancelled) {const item = queue[0]; const form = new FormData(); form.append('files', item.file); form.set('request_id', item.id); $('#upload-progress').value = 0; await upload(form, item.file.name); queue.shift(); renderQueue(); refresh();}
      if (!cancelled) toast('已保存，其他设备即将同步');
    } catch (error) {toast(error.message);} finally {busy = false; currentXHR = null; $('#send-button').disabled = false; text.disabled = false; $('#upload-status').hidden = true; renderQueue(); refresh(); setTimeout(bottom, 200);}
  });
  $('#cancel-upload').addEventListener('click', () => {cancelled = true; currentXHR?.abort();});
  async function copy(value) {try {if (navigator.clipboard && window.isSecureContext) await navigator.clipboard.writeText(value); else {const fallback = document.createElement('textarea'); fallback.value = value; fallback.style.position = 'fixed'; fallback.style.opacity = '0'; document.body.append(fallback); fallback.focus(); fallback.select(); fallback.setSelectionRange(0, value.length); const ok = document.execCommand('copy'); fallback.remove(); if (!ok) throw new Error();} toast('已复制');} catch {toast('请长按文字选择复制；一键复制需浏览器支持或 HTTPS');}}
  document.addEventListener('click', async e => {
    const archive = e.target.closest('[data-date]'); if (archive) {$('#filters [name=date]').value = archive.dataset.date; htmx.trigger($('#filters'), 'submit'); $('#sidebar').classList.remove('open'); return;}
    const copyButton = e.target.closest('[data-copy],[data-copy-message]'); if (copyButton && !window.getSelection().toString()) {await copy(copyButton.closest('.message').querySelector('.text-bubble').textContent); return;}
    const remove = e.target.closest('[data-delete]'); if (remove && confirm('删除这条消息？所有设备将同步删除。文件保留至手动清理。')) {const response = await fetch(remove.dataset.delete, {method:'POST',headers:{'X-CSRFToken':csrf}}); if (response.ok) {remove.closest('.message').remove(); refresh(); toast('消息已删除');} else toast('删除失败，请刷新后重试');}
  });
  window.addEventListener('beforeunload', e => {if (busy) {e.preventDefault(); e.returnValue = '';}});
})();
