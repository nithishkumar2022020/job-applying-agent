const test = require('node:test');
const assert = require('node:assert/strict');
const manifest = require('../extension/manifest.json');

test('AI is loopback-only and detection grants site access only on explicit opt-in', () => {
  assert.deepEqual(manifest.permissions, ['activeTab', 'scripting', 'storage']);
  assert.deepEqual(manifest.optional_host_permissions, ['http://127.0.0.1:8011/*','https://*/*']);
  assert.equal(manifest.host_permissions, undefined);
  assert.deepEqual(manifest.background, {service_worker:'background.js'});
  assert.equal(manifest.content_scripts, undefined);
  assert.equal(manifest.content_security_policy.extension_pages, "script-src 'self'; object-src 'none'");
});
