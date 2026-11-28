const test = require('node:test');
const assert = require('node:assert/strict');
const manifest = require('../extension/manifest.json');

test('AI connection adds only an optional loopback host, not required host access', () => {
  assert.deepEqual(manifest.permissions, ['activeTab', 'scripting', 'storage']);
  assert.deepEqual(manifest.optional_host_permissions, ['http://127.0.0.1:8011/*']);
  assert.equal(manifest.host_permissions, undefined);
  assert.equal(manifest.background, undefined);
  assert.equal(manifest.content_scripts, undefined);
  assert.equal(manifest.content_security_policy.extension_pages, "script-src 'self'; object-src 'none'");
});
