"use strict";
(() => {
  function initialize() {
    if (!$('applications') || $('applicationWorkspace')) return;
    const panel = document.createElement('section');
    panel.id = 'applicationWorkspace';
    panel.className = 'surface';
    panel.innerHTML = '<h2>Approval-first application workspace</h2><p>Preparation, document approval, attachment review and submission are separate. Nothing here submits an application. A final click or attempt is not a submitted outcome.</p><p id="workspaceStatus" role="status">Connect your local backend to view private workspaces.</p><div class="toolbar"><label>Selected job<select id="workspaceJob"><option value="">Choose an active listing</option></select></label><button id="workspaceCreate" disabled>Create workspace</button><button id="workspaceRefresh" class="secondary" disabled>Refresh saved workspaces</button></div><h3>Saved workspaces</h3><div id="workspaceRows"></div><div id="workspaceDetail"></div>';
    $('applications').querySelector('.standard-intro').after(panel);
    let selected = null, busy = false, loaded = false, signature = '';
    const labels = {opened_link: 'Official application link reviewed', fields_reviewed: 'Application fields reviewed', documents_reviewed: 'Documents reviewed (not approved for attachment)', attachment_reviewed: 'Correct job and exact attachment reviewed', submission_attempted: 'Submission attempted — outcome unknown', user_confirmed_submitted: 'I personally observed submission confirmation', response_received: 'I received a response', withdrawn: 'I withdrew this application'};
    const handled = new WeakSet();
    function controls() {
      for (const input of panel.querySelectorAll('button,input,textarea,select')) input.disabled = busy || !state.live;
      $('workspaceCreate').disabled = busy || !state.live || !$('workspaceJob').value;
      if ($('workspacePrepareDocuments')) $('workspacePrepareDocuments').disabled = busy || !state.live || !selected?.available;
      const record = $('workspaceRecord');
      if (record) {
        for (const option of $('workspaceEvent').options) {
          const preparation = ['opened_link', 'fields_reviewed', 'documents_reviewed', 'attachment_reviewed', 'submission_attempted'].includes(option.value);
          option.disabled = selected.status === 'withdrawn' || (preparation && (!selected.available || ['user_attested_submitted', 'response_received'].includes(selected.status))) || (option.value === 'submission_attempted' && !Object.values(selected.checklist).every(Boolean));
        }
        if ($('workspaceEvent').selectedOptions[0]?.disabled) {
          $('workspaceEvent').value = [...$('workspaceEvent').options].find(option => !option.disabled)?.value || '';
          $('workspaceConfirmed').checked = false;
        }
        const event = $('workspaceEvent').value;
        const attestation = ['user_confirmed_submitted', 'response_received', 'withdrawn'].includes(event);
        record.disabled = busy || !state.live || !event || selected.status === 'withdrawn' ||
          (!selected.available && !attestation) ||
          (attestation && (!$('workspaceConfirmed').checked || !$('workspaceNote').value.trim()));
      }
    }
    function updateJobs() {
      const jobs = (state.payload.jobs || []).filter(job => job.active && job.status !== 'excluded');
      const next = JSON.stringify(jobs.map(job => [job.id, job.company, job.title]));
      if (signature !== next) {
        signature = next;
        const previous = $('workspaceJob').value;
        $('workspaceJob').innerHTML = '<option value="">Choose an active listing</option>' + jobs.map(job => '<option value="' + esc(job.id) + '">' + esc(job.company) + ' · ' + esc(job.title) + '</option>').join('');
        $('workspaceJob').value = previous;
      }
      controls();
    }
    async function request(path, body) {
      return api('/api/workspace/applications' + path, body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    }
    async function rows() {
      const values = await request('');
      $('workspaceRows').innerHTML = values.map(item => '<div class="application-row"><button class="text-button" data-workspace-id="' + esc(item.id) + '">' + esc(item.job.company) + ' · ' + esc(item.job.title) + '</button><span>' + esc(item.status.replaceAll('_', ' ')) + ' · ' + item.revision + ' activity entries (not proof)</span></div>').join('') || '<p>No workspaces yet. Saved job bookmarks and legacy history remain unchanged.</p>';
      loaded = true;
    }
    function render(value) {
      selected = value;
      const url = safeUrl(value.job.apply_url);
      const documentLinks = Object.entries(value.documents.links).map(([variant, path]) => '<a href="' + esc(safeUrl(new URL(path, backend || location.origin).href)) + '" target="_blank" rel="noopener noreferrer">Preview ' + esc(variant.replaceAll('_', ' ')) + '</a>').join(' · ');
      $('workspaceDetail').innerHTML = '<h3>' + esc(value.job.company) + ' · ' + esc(value.job.title) + '</h3><p><b>Outcome: ' + esc(value.status.replaceAll('_', ' ')) + '</b> · Never portal-verified</p><p>Source: ' + esc(value.source) + '</p><p><b>Next action:</b> ' + esc(value.next_action) + '</p>' + value.warnings.map(warning => '<p class="record-warning">' + esc(warning) + '</p>').join('') + (url ? '<p><a href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">Open official employer application (manual)</a></p>' : '<p>No safe official application URL available.</p>') + '<h4>Documents: ' + esc(value.documents.status) + '</h4><p>' + esc(value.documents.warning) + '</p><p>' + documentLinks + '</p><h4>Per-job review checklist</h4><ul>' + Object.entries(value.checklist).map(([event, done]) => '<li>' + (done ? 'Recorded: ' : 'Not recorded: ') + esc(labels[event]) + '</li>').join('') + '</ul><form id="workspaceForm"><label>Action to record<select id="workspaceEvent">' + Object.entries(labels).map(([event, label]) => '<option value="' + event + '">' + esc(label) + '</option>').join('') + '</select></label><label>Private note (required for outcome attestations)<textarea id="workspaceNote" maxlength="2000" rows="3"></textarea></label><label class="check-line"><input id="workspaceConfirmed" type="checkbox">I personally confirm the selected outcome and explain what I observed in my note. This is my attestation, not independent portal proof.</label><button id="workspaceRecord">Record action — never submit</button></form><h4>Append-only activity</h4><ol>' + value.events.map(entry => '<li><b>' + esc(labels[entry.event]) + '</b> · ' + esc(entry.at) + ' · ' + esc(entry.source) + '<p style="overflow-wrap:anywhere;white-space:pre-wrap">' + esc(entry.note) + '</p></li>').join('') + '</ol>';
      const prepare = document.createElement('button');
      prepare.id = 'workspacePrepareDocuments';
      prepare.className = 'secondary';
      prepare.textContent = 'Prepare PDFs';
      prepare.onclick = () => window.dispatchEvent(new CustomEvent('roleatlas-prepare-documents', {detail: {jobId: selected.job.id}}));
      $('workspaceDetail').querySelector('h4').before(prepare);
      const observations = document.createElement('section');
      observations.id = 'workspaceObservations';
      observations.innerHTML = '<h4>Extension-reported observations — unconfirmed</h4><p>Reports only: not human review, attachment approval, portal proof or confirmed submission. These do not complete the checklist.</p>' + ((value.observations || []).map(entry => '<p><b>' + esc(entry.event.replaceAll('_', ' ')) + '</b> · extension-reported / unconfirmed · ' + esc(entry.at) + '</p>').join('') || '<p>No extension observations recorded.</p>');
      $('workspaceDetail').append(observations);
      $('workspaceForm').onsubmit = event => {
        event.preventDefault();
        const body = {revision: selected.revision, event: $('workspaceEvent').value, note: $('workspaceNote').value, confirmed: $('workspaceConfirmed').checked};
        action(async () => render(await request('/' + encodeURIComponent(selected.id) + '/events', body)));
      };
      $('workspaceEvent').onchange = () => { $('workspaceConfirmed').checked = false; controls(); };
      $('workspaceNote').oninput = controls;
      $('workspaceConfirmed').onchange = controls;
      controls();
    }
    async function action(task) {
      if (busy || !state.live) return;
      busy = true; controls();
      try {
        await task(); await rows();
        window.dispatchEvent(new Event('roleatlas-application-updated'));
        $('workspaceStatus').textContent = 'Saved locally. No application submitted or verified by this workspace.';
      } catch (error) {
        $('workspaceStatus').textContent = error.message + ' Refresh before retrying a stale revision; your note is retained until refresh.';
      } finally { busy = false; controls(); }
    }
    $('workspaceJob').onchange = controls;
    $('workspaceCreate').onclick = () => action(async () => render(await request('', {job_id: $('workspaceJob').value})));
    $('workspaceRefresh').onclick = () => action(async () => { if (selected) render(await request('/' + encodeURIComponent(selected.id))); });
    $('workspaceRows').onclick = event => {
      const button = event.target.closest('[data-workspace-id]');
      if (button) action(async () => render(await request('/' + encodeURIComponent(button.dataset.workspaceId))));
    };
    function open(event) {
      if (handled.has(event)) return;
      handled.add(event);
      const jobId = event.detail?.jobId;
      if (typeof jobId !== 'string' || !jobId || jobId.length > 200) return;
      if ($('jobDialog')?.open) $('jobDialog').close();
      showTab('applications'); updateJobs();
      $('workspaceJob').value = jobId;
      action(async () => render(await request('', {job_id: jobId})));
      panel.scrollIntoView({block: 'start', behavior: 'instant'});
    }
    document.addEventListener('roleatlas-open-application', open);
    window.addEventListener('roleatlas-open-application', open);
    setInterval(() => {
      if (state.tab !== 'applications') return;
      updateJobs();
      if (!loaded && state.live && !busy) action(async () => {});
    }, 2000);
    updateJobs();
    if (state.live && state.tab === 'applications') action(async () => {});
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize, {once: true});
  else initialize();
})();
