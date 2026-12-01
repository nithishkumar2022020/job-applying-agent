(() => {
  const origin = 'http://127.0.0.1:8011';
  let connection = null, version = '', callbacks = null, flight = null, timer = null, ready = Promise.resolve();
  const element = id => document.getElementById(id);
  const status = text => {element('sync-status').textContent = text;};
  function headers() {return connection ? {Authorization: 'Bearer ' + connection.token, 'X-RoleAtlas-Extension': chrome.runtime.id} : {};}
  async function request(path, body) {
    const controller = new AbortController(), timeout = setTimeout(() => controller.abort(), 5000);
    try {
      const response = await fetch(origin + '/api/extension-sync/' + path, {method: body ? 'POST' : 'GET',
        headers: {'X-RoleAtlas-Extension': chrome.runtime.id, ...headers(), ...(body ? {'Content-Type': 'application/json'} : {})},
        ...(body ? {body: JSON.stringify(body)} : {}), credentials: 'omit', redirect: 'error', cache: 'no-store', signal: controller.signal});
      if (!response.ok) throw new Error(response.status === 403 ? 'Connection expired or revoked. Connect again using a new dashboard code.' : 'Local profile service unavailable.');
      return await response.json();
    } finally {clearTimeout(timeout);}
  }
  function refresh() {
    if (!connection) return Promise.resolve(false);
    if (flight) return flight;
    const expected = connection;
    flight = (async () => {
      try {
        const result = await request('profile');
        if (connection !== expected) return false;
        const profile = ApplyRules.validateProfile(result.profile);
        if (!/^[a-f0-9]{64}$/.test(result.revision)) throw new Error('Invalid profile revision; no details loaded.');
        const changed = version !== result.revision;
        if (changed) {version = result.revision; callbacks.updated(profile);}
        status('Connected. Website saves sync automatically while this popup is open and before every scan/fill. Last checked ' + new Date().toLocaleTimeString() + '.');
        return changed;
      } catch (error) {
        if (connection === expected) {version = ''; callbacks.unavailable(); status(error.message + ' No cached synced profile will be filled. Start the local backend or reconnect.');}
        throw error;
      }
    })().finally(() => {flight = null;});
    return flight;
  }
  async function disconnect() {
    clearInterval(timer); connection = null; version = '';
    if (chrome.storage.local) await chrome.storage.local.remove('roleatlasConnection');
    callbacks?.unavailable(); status('Disconnected. Your website profile is unchanged.');
  }
  function poll() {clearInterval(timer);timer = setInterval(() => {if (!callbacks.paused()) refresh().catch(() => {});}, 10000);}
  function init(next) {
    callbacks = next;
    element('sync-connect').onclick = async () => {
      if (callbacks.paused()) return;
      element('sync-connect').disabled = true;
      try {
        const allowed = await chrome.permissions.request({origins: [origin + '/*']});
        if (!allowed) throw new Error('Local connection permission declined.');
        const result = await request('pair', {code: element('sync-code').value.trim()});
        if (typeof result.token !== 'string' || !/^[A-Za-z0-9_-]{30,100}$/.test(result.token)) throw new Error('Invalid connection response.');
        if (flight) await flight.catch(() => {});
        connection = {token: result.token}; version = '';
        await chrome.storage.local.set({roleatlasConnection: connection});
        await chrome.storage.session.remove('candidate');
        element('sync-code').value = '';
        await refresh(); poll();
      } catch (error) {status(error.message + ' Open local RoleAtlas → Apply assistant → Connect extension.');}
      finally {element('sync-connect').disabled = false;}
    };
    element('sync-disconnect').onclick = () => {if (callbacks.paused()) {status('Stop the current action before disconnecting.');return;}return disconnect();};
    ready = (async () => {
      await chrome.storage.local?.setAccessLevel?.({accessLevel: 'TRUSTED_CONTEXTS'});
      const saved = chrome.storage.local ? await chrome.storage.local.get('roleatlasConnection') : {};
      if (!saved.roleatlasConnection?.token) return;
      if (!/^[A-Za-z0-9_-]{30,100}$/.test(saved.roleatlasConnection.token)) throw new Error('Invalid saved connection. Connect again.');
      connection = saved.roleatlasConnection;
      await refresh(); poll();
    })().catch(error => {status(error.message + ' Synced profile unavailable; check the local backend.');poll();});
    return ready;
  }
  async function check() {await ready; if (connection) return await refresh(); return false;}
  globalThis.RoleAtlasProfileSync = {init, check, disconnect, headers, revision:()=>version, connected: () => Boolean(connection)};
})();
