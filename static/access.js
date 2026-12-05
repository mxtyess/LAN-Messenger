/* Session access dialogs and cloud management. Codes are verified only by Django. */
(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const dialog = $('#security-dialog'), gateForm = $('#security-form');
  const csrf = gateForm?.querySelector('[name=csrfmiddlewaretoken]').value;
  const notify = text => {
    const el = $('#toast'); el.textContent = text; el.classList.add('visible');
    setTimeout(() => el.classList.remove('visible'), 4000);
  };
  const refresh = () => window.htmx?.trigger(document.body, 'refresh');
  let gateLink, renameLink;
  document.addEventListener('click', e => {
    const closer = e.target.closest('[data-close-dialog]');
    if (closer) { closer.closest('dialog').close(); return; }
    const gate = e.target.closest('[data-gate]');
    if (gate && dialog?.showModal) {
      e.preventDefault(); gateLink = gate;
      gateForm.action = gate.dataset.gate;
      gateForm.elements.next.value = gate.dataset.next || '/drive/';
      gateForm.elements.code.value = '';
      $('#security-title').textContent = gate.dataset.gateTitle || '输入安全码';
      $('#security-error').textContent = '';
      dialog.showModal(); gateForm.elements.code.focus(); return;
    }
    const rename = e.target.closest('[data-rename]');
    if (rename) {
      renameLink = rename; $('#rename-form').action = rename.dataset.rename;
      $('#rename-name').value = rename.dataset.fileName;
      $('#rename-error').textContent = ''; $('#rename-dialog').showModal();
      $('#rename-name').focus(); $('#rename-name').select();
    }
  });
  for (const el of document.querySelectorAll('.security-dialog')) {
    el.addEventListener('click', e => {if (e.target === el) el.close();});
    el.addEventListener('close', () => {
      if (el === dialog) {gateForm.elements.code.value = ''; gateLink?.focus();}
      else renameLink?.focus();
    });
  }
  gateForm?.addEventListener('submit', async e => {
    e.preventDefault(); const button = gateForm.querySelector('[type=submit]');
    if (button.disabled) return; button.disabled = true; button.textContent = '正在验证…';
    $('#security-error').textContent = '';
    try {
      const response = await fetch(gateForm.action, {method:'POST', body:new FormData(gateForm), headers:{'X-CSRFToken':csrf, Accept:'application/json'}});
      let result; try {result = await response.json();} catch {throw new Error('验证失败，请刷新页面后重试。');}
      if (!response.ok) throw new Error(result.error || '安全码验证失败');
      gateForm.elements.code.value = ''; dialog.close();
      if (result.redirect.includes('/drive/files/') && result.redirect.endsWith('/download/')) {
        // Attachment navigation leaves this document visible. Refresh the server-
        // rendered access controls too, so the user can immediately relock.
        const chromeResponse = await fetch('/drive/');
        if (!chromeResponse.ok) throw new Error('下载已解锁，请刷新云盘后继续。');
        const chrome = new DOMParser().parseFromString(await chromeResponse.text(),'text/html');
        for (const id of ['drive-lock-controls','drive-access-intro']) {
          const current = document.getElementById(id), updated = chrome.getElementById(id);
          if (current && updated) current.replaceWith(document.importNode(updated,true));
        }
        refresh(); window.location.assign(result.redirect);
      } else window.location.assign(result.redirect);
    } catch (error) {
      if (dialog.open) {$('#security-error').textContent = error.message; gateForm.elements.code.select();}
      else notify(error.message);
    }
    finally {button.disabled = false; button.textContent = '验证并继续';}
  });
  $('#rename-form')?.addEventListener('submit', async e => {
    e.preventDefault(); const form = e.currentTarget, button = form.querySelector('[type=submit]');
    button.disabled = true;
    try {
      const response = await fetch(form.action, {method:'POST', body:new FormData(form), headers:{'X-CSRFToken':csrf}});
      if (!response.ok) {let result; try {result=await response.json();} catch {} throw new Error(result?.error || '重命名失败，请确认管理员登录仍有效。');}
      $('#rename-dialog').close(); refresh(); notify('文件已重命名');
    } catch (error) {$('#rename-error').textContent = error.message;}
    finally {button.disabled = false;}
  });
  document.body.addEventListener('htmx:responseError', e => {
    try {const data = JSON.parse(e.detail.xhr.responseText); if (data.gate_url) window.location.assign(data.gate_url);} catch {}
  });
  const uploadForm = $('#drive-upload-form'), input = $('#drive-file-input');
  if (!uploadForm || !input) return;
  let xhr, busy = false;
  const randomId = () => '10000000-1000-4000-8000-100000000000'.replace(/[018]/g,c => (Number(c)^crypto.getRandomValues(new Uint8Array(1))[0]&15>>Number(c)/4).toString(16));
  input.addEventListener('change', async () => {
    if (busy || !input.files.length) return;
    const files = Array.from(input.files); busy = true; input.disabled = true;
    $('#drive-upload-status').hidden = false;
    try {
      for (let index=0; index<files.length; index++) {
        const file = files[index]; $('#drive-upload-progress').value = 0;
        await new Promise((resolve,reject) => {
          xhr = new XMLHttpRequest(); xhr.open('POST',uploadForm.action); xhr.setRequestHeader('X-CSRFToken',csrf); xhr.timeout=3600000;
          const data = new FormData(); data.append('files',file); data.set('request_id',randomId());
          $('#drive-upload-label').textContent = `${file.name}（${index+1}/${files.length}）`;
          xhr.upload.onprogress = e => {if(e.lengthComputable) $('#drive-upload-progress').value = Math.round(e.loaded/e.total*100);};
          xhr.onload = () => {if(xhr.status>=200 && xhr.status<300) resolve(); else {let data; try {data=JSON.parse(xhr.responseText);}catch{} reject(new Error(data?.error || '上传失败，请检查登录状态或文件大小。'));}};
          xhr.onerror = () => reject(new Error('网络中断，已成功发布的文件会保留。'));
          xhr.ontimeout = () => reject(new Error('上传超时，请重试。'));
          xhr.onabort = () => reject(new Error('已取消后续上传，请刷新确认服务器已接收的文件。'));
          xhr.send(data);
        });
        refresh();
      }
      notify('文件已发布到云盘');
    } catch(error) {notify(error.message);}
    finally {busy=false; xhr=null; input.disabled=false; input.value=''; $('#drive-upload-status').hidden=true; refresh();}
  });
  $('#drive-upload-cancel').addEventListener('click',() => xhr?.abort());
  window.addEventListener('beforeunload',e => {if(busy){e.preventDefault();e.returnValue='';}});
})();
