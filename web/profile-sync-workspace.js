(() => {
  const assistant = document.getElementById('assistant');
  if (!assistant) return;
  const panel = document.createElement('section');
  panel.className = 'surface'; panel.id = 'extensionSyncSettings';
  panel.innerHTML = '<h2>Connect extension once. Save your profile here.</h2><p>After connecting, website profile saves are loaded automatically when you open the extension and before scanning or filling. No profile exports or imports are needed. Changed details invalidate old approvals; existing employer answers are never overwritten.</p><button id="syncGenerate" disabled>Connect extension — get one-time code</button><label>Connection code (expires in five minutes)<input id="syncConnectionCode" type="password" readonly autocomplete="off"></label><button id="syncCopy" class="secondary" disabled>Copy connection code</button><button id="syncRevoke" class="secondary" disabled>Revoke extension connections</button><p id="syncDashboardStatus" role="status">Connecting to local backend…</p>';
  assistant.prepend(panel);
  const element = id => document.getElementById(id);
  let connectionSignature = '';
  async function call(path, body) {
    const response = await fetch('/api/extension-sync/' + path, {method: body ? 'POST' : 'GET', headers: body ? {'Content-Type': 'application/json'} : {}, ...(body ? {body: '{}'} : {}), cache: 'no-store', credentials: 'omit', redirect: 'error'});
    if (!response.ok) throw new Error('Open the local RoleAtlas dashboard with the backend running.');
    return response.json();
  }
  async function refresh() {
    try {
      const result = await call('connections');
      const next = JSON.stringify(result.clients);
      if (connectionSignature && connectionSignature !== next) {element('syncConnectionCode').value = '';element('syncCopy').disabled = true;}
      connectionSignature = next;
      element('syncGenerate').disabled = false; element('syncRevoke').disabled = !result.clients.length;
      if (!element('syncConnectionCode').value) element('syncDashboardStatus').textContent = result.clients.length ? result.clients.length + ' extension connection(s). Save your Profile tab; the extension loads updates automatically.' : 'Generate a code, paste it into the extension once and click Connect once. After that, just save your profile here.';
    } catch (error) {element('syncGenerate').disabled = true;element('syncRevoke').disabled = true;element('syncDashboardStatus').textContent = error.message;}
  }
  element('syncGenerate').onclick = async () => {
    try {const result = await call('connection-code', true);element('syncConnectionCode').value = result.code;element('syncCopy').disabled = false;element('syncDashboardStatus').textContent = 'Paste this code into the extension’s Automatic website profile sync section. It works once and expires in five minutes. Never share it.';}
    catch (error) {element('syncDashboardStatus').textContent = error.message;}
  };
  element('syncCopy').onclick = async () => {
    try {await navigator.clipboard.writeText(element('syncConnectionCode').value);element('syncDashboardStatus').textContent = 'Code copied. Paste it into the extension and click Connect once.';}
    catch {element('syncConnectionCode').type = 'text';element('syncConnectionCode').select();element('syncDashboardStatus').textContent = 'Copy the selected code and paste it into the extension.';}
  };
  element('syncRevoke').onclick = async () => {
    if (!confirm('Disconnect all paired extensions? They will stop loading your profile until you reconnect them.')) return;
    try {await call('revoke', true);element('syncConnectionCode').value = '';element('syncCopy').disabled = true;await refresh();}
    catch (error) {element('syncDashboardStatus').textContent = error.message;}
  };
  const fallback = document.getElementById('exportApplyProfile');
  if (fallback) {fallback.textContent = 'Offline JSON fallback';const step = fallback.closest('.setup-step');if (step) {step.querySelector('h3').textContent = 'Keep your profile on this website';step.querySelector('p').textContent = 'Use automatic sync above. JSON is only an optional offline fallback, not a required step.';}}
  refresh();setInterval(refresh, 10000);
})();
