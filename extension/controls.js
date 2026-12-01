(() => {
  const hosts = [
    [/(^|\.)myworkdayjobs\.com$|(^|\.)myworkdaysite\.com$/, 'workday'],
    [/(^|\.)oraclecloud\.com$/, 'oracle'],
    [/(^|\.)successfactors\.(com|eu)$|(^|\.)sapsf\.(com|eu)$|(^|\.)jobs2web\.com$/, 'successfactors'],
    [/(^|\.)smartrecruiters\.com$/, 'smartrecruiters'],
    [/(^|\.)greenhouse\.io$/, 'greenhouse'], [/(^|\.)lever\.co$/, 'lever'],
    [/(^|\.)ashbyhq\.com$/, 'ashby'], [/(^|\.)icims\.com$/, 'icims'],
    [/(^|\.)peoplestrong\.com$/, 'peoplestrong'], [/(^|\.)darwinbox\.(in|com)$/, 'darwinbox'],
    [/(^|\.)keka\.com$/, 'keka'], [/(^|\.)eightfold\.ai$/, 'eightfold']
  ];
  function platform(url, root) {
    try {
      const host = new URL(url).hostname.toLowerCase();
      for (const [pattern, name] of hosts) if (pattern.test(host)) return name;
    } catch {}
    const markers = [['[data-automation-id]', 'workday'], ['oj-input-text,oj-select-single', 'oracle'],
      ['.ph-apply-form,[data-ph-id]', 'phenom'], ['spl-input,spl-select', 'smartrecruiters']];
    for (const [selector, name] of markers) if (root.querySelector(selector)) return name;
    return 'custom';
  }
  function linkedList(element) {
    const identifiers = (element.getAttribute('aria-controls') || element.getAttribute('aria-owns') || '').trim().split(/\s+/).filter(Boolean);
    if (identifiers.length !== 1) return null;
    const matches = [...element.getRootNode().querySelectorAll('[id]')].filter(node => node.id === identifiers[0]);
    return matches.length === 1 && matches[0].getAttribute('role') === 'listbox' ? matches[0] : null;
  }
  function dropdownEmpty(element) {
    const current = element.getAttribute('aria-valuetext');
    if (current?.trim()) return false;
    return /^(?:select|choose|please select)\b/i.test(element.textContent.trim()) || !element.textContent.trim();
  }
  function radioGroup(element) {
    if (!element.name || element.type !== 'radio') return [];
    const group = element.closest('fieldset,[role="radiogroup"]');
    if (!group) return [];
    const members = [...element.getRootNode().querySelectorAll('input[type="radio"]')].filter(node => node.name === element.name && node.form === element.form);
    return members.length >= 2 && members.every(node => node.closest('fieldset,[role="radiogroup"]') === group) ? members : [];
  }
  function groupLabel(element) {
    const group = element.closest('fieldset,[role="radiogroup"]');
    if (!group) return '';
    const linked = (group.getAttribute('aria-labelledby') || '').split(/\s+/).map(id => element.getRootNode().getElementById(id)?.textContent || '').join(' ').trim();
    return linked || group.getAttribute('aria-label') || group.querySelector(':scope > legend')?.textContent || '';
  }
  const controls = {platform, linkedList, dropdownEmpty, radioGroup, groupLabel};
  globalThis.RoleAtlasControls = controls;
  if (typeof module !== 'undefined') module.exports = controls;
})();
