"use strict";
(() => {
  const key = 'roleatlas_applied_jobs_v1';
  const submitted = new Set(['submitted', 'applied', 'confirmed_submitted', 'user_attested_submitted', 'response_received']);
  function canonical(value) {
    try {
      const url = new URL(value);
      if (!['http:', 'https:'].includes(url.protocol)) return '';
      url.hash = '';
      for (const name of [...url.searchParams.keys()]) {
        if (/^utm_/i.test(name) || ['source', 'ref', 'referrer', 'trid', 'oga', 'lever-source', 'lever-origin'].includes(name.toLowerCase())) url.searchParams.delete(name);
      }
      url.searchParams.sort();
      url.pathname = url.pathname.replace(/\/+$/, '');
      if (['jobs.lever.co', 'jobs.ashbyhq.com'].includes(url.hostname)) url.pathname = url.pathname.replace(/\/apply$/, '');
      if (url.hostname.endsWith('.freshteam.com')) url.pathname = url.pathname.replace(/(\/jobs\/[^/]+)(?:\/.*)?$/, '$1');
      if (url.hostname === 'jobs.smartrecruiters.com') url.pathname = url.pathname.replace(/(\/\d+)-[^/]*$/, '$1');
      return url.href;
    } catch { return ''; }
  }
  function identity(job) {
    return {ids: [...new Set([job.id, ...(job.aliases || [])].filter(value => typeof value === 'string' && value))], url: canonical(job.apply_url)};
  }
  function matches(record, job) {
    const candidate = identity(job);
    return Boolean((record.url && candidate.url === record.url) || candidate.ids.some(id => record.ids.includes(id)));
  }
  function fromHistory(record) {
    const attested = (record.events || []).some(event => event.event === 'user_confirmed_submitted');
    if (!submitted.has(record.status) && !attested) return null;
    const job = record.job || {apply_url: record.job_url};
    const value = identity({...job, aliases: [...(job.aliases || []), ...(record.aliases || [])]});
    return value.ids.length || value.url ? value : null;
  }
  function create(storage) {
    let records = [];
    try {
      const saved = JSON.parse(storage.getItem(key) || '[]');
      if (Array.isArray(saved)) records = saved.filter(record => record && Array.isArray(record.ids) && record.ids.every(id => typeof id === 'string') && typeof record.url === 'string');
    } catch {}
    function add(value) {
      if (!value) return;
      if (!records.some(record => record.url === value.url && JSON.stringify(record.ids) === JSON.stringify(value.ids))) records.push(value);
    }
    return {
      has: job => records.some(record => matches(record, job)),
      mark(job) {
        const previous = records.slice();
        add(identity(job));
        try { storage.setItem(key, JSON.stringify(records)); }
        catch (error) { records = previous; throw error; }
      },
      ingest(history) {
        history.forEach(record => add(fromHistory(record)));
        try { storage.setItem(key, JSON.stringify(records)); } catch {}
      },
      sync() {
        try {
          const saved = JSON.parse(storage.getItem(key) || '[]');
          if (Array.isArray(saved)) for (const record of saved) {
            if (record && Array.isArray(record.ids) && record.ids.every(id => typeof id === 'string') && typeof record.url === 'string') add(record);
          }
        } catch {}
      }
    };
  }
  const exported = {create, canonical, fromHistory};
  if (typeof module !== 'undefined') module.exports = exported;
  else globalThis.RoleAtlasAppliedJobs = exported;
})();
