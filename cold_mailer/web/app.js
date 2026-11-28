'use strict';

const state = { contacts: [], drafts: [], reviews: [], refinement: {}, suppressions: [], sources: [], sourceReviewedAt: '', stats: {}, profile: {}, selected: null, dirty: false, view: 'drafts', pending: false };
const byId = identifier => document.getElementById(identifier);
const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[character]));
const icon = name => `<svg class="icon" aria-hidden="true"><use href="#icon-${name}"/></svg>`;
const labels = { draft: 'Needs review', approved: 'Approved', rejected: 'Rejected', suppressed: 'Suppressed' };
let toastTimer;

function readableDate(value) {
  if (!value) return 'Not yet';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Unknown date' : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

function externalLink(url, text) {
  try {
    const parsed = new URL(url);
    if (!['https:', 'http:'].includes(parsed.protocol)) return '';
    return `<a class="source-link" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(text)}${icon('link')}</a>`;
  } catch { return ''; }
}

function badge(status) {
  return `<span class="status-badge status-${escapeHtml(status)}">${escapeHtml(labels[status] || status)}</span>`;
}

function toast(message, error = false) {
  clearTimeout(toastTimer);
  byId('toast').textContent = message;
  byId('toast').classList.toggle('error', error);
  byId('toast').hidden = false;
  toastTimer = setTimeout(() => { byId('toast').hidden = true; }, 6000);
}

async function api(path, options = {}) {
  const response = await fetch(path, { cache: 'no-store', ...options, headers: { 'Content-Type': 'application/json', ...options.headers } });
  if (!response.ok) {
    let message = `The workspace returned ${response.status}. Please try again.`;
    try {
      const result = await response.json();
      const detail = result.detail;
      if (detail?.message) {
        message = detail.message;
        if (detail.fields?.length) message += ' ' + detail.fields.map(field => `${field.field}: ${field.message}`).join('; ');
      }
    } catch {}
    throw new Error(message);
  }
  return options.asBlob ? response.blob() : response.json();
}

function post(path, data) {
  return api('/api/outreach' + path, { method: 'POST', body: JSON.stringify(data) });
}

async function refresh() {
  const [contacts, drafts, suppressions, stats, profile, sources, refinement, reviews] = await Promise.all([
    api('/api/outreach/contacts'), api('/api/outreach/drafts'), api('/api/outreach/suppressions'), api('/api/outreach/stats'), api('/api/profile'), api('/api/recruiting-sources'),
    api('/api/outreach/refinement'), api('/api/outreach/reviews'),
  ]);
  Object.assign(state, { contacts: contacts.contacts, drafts: drafts.drafts, reviews: reviews.reviews, refinement, suppressions: suppressions.suppressions, stats, profile, sources: sources.sources, sourceReviewedAt: sources.reviewed_at });
  if (!state.drafts.some(draft => draft.id === state.selected)) state.selected = state.drafts[0]?.id ?? null;
  byId('connectionAlert').hidden = true;
  render();
}

function connectionError(error) {
  byId('connectionAlert').textContent = `The local workspace could not be loaded. ${error.message} Start the standalone server on port 8021; this is not a hosted sending service.`;
  byId('connectionAlert').hidden = false;
}

function render() {
  const stats = state.stats;
  byId('metricContacts').textContent = stats.contacts ?? 0;
  byId('metricReview').textContent = stats.statuses?.draft ?? 0;
  byId('metricApproved').textContent = stats.statuses?.approved ?? 0;
  byId('metricExports').textContent = stats.eml_exports ?? 0;
  byId('draftTotal').textContent = state.drafts.length;
  byId('navDraftCount').textContent = state.drafts.length;
  byId('suppressionTotal').textContent = state.suppressions.length;
  byId('identityName').textContent = state.profile.personal?.full_name || 'Your local profile';
  byId('identityEmail').textContent = stats.sender_email || 'Sender not configured';
  byId('providerTitle').textContent = stats.provider === 'gmail' ? 'Gmail identity' : 'Provider unconfigured';
  const experience = state.profile.skills_and_experience || {};
  const education = state.profile.education || {};
  const facts = [];
  if (experience.full_time_months != null) facts.push(`${experience.full_time_months} months full-time`);
  if (experience.internship_months_minimum != null) facts.push(`separately ≥${experience.internship_months_minimum} months internship`);
  if (education.degree && education.field_of_study) facts.push(`${education.degree} · ${education.field_of_study}${education.graduation_year ? ' · ' + education.graduation_year : ''}`);
  if (state.profile.career_details?.current_notice_period_days === 0) facts.push('Immediate joiner');
  byId('profileFacts').textContent = facts.join('  /  ') || 'Only known facts from your local profile are included.';
  renderDraftList();
  renderEditor();
  renderContacts();
  renderSources();
  renderSuppressions();
}

function renderDraftList() {
  const search = byId('draftSearch').value.toLowerCase().trim();
  const status = byId('statusFilter').value;
  const drafts = state.drafts.filter(draft => (!status || draft.status === status) && `${draft.company} ${draft.role} ${draft.recipient_email}`.toLowerCase().includes(search));
  byId('visibleDraftCount').textContent = drafts.length;
  byId('draftList').innerHTML = drafts.length ? drafts.map(draft => `<button class="draft-item${state.selected === draft.id ? ' selected' : ''}" data-draft="${escapeHtml(draft.id)}" aria-pressed="${state.selected === draft.id}"><span class="item-top"><span class="company-avatar">${escapeHtml(draft.company[0]?.toUpperCase())}</span><span><span class="company-name">${escapeHtml(draft.company)}</span><span class="item-date">${readableDate(draft.updated_at)} · Revision ${draft.revision}</span></span></span><span class="item-role">${escapeHtml(draft.role)}</span><span class="item-email">${escapeHtml(draft.recipient_email)}</span>${badge(draft.status)}</button>`).join('') : `<div class="list-empty">${state.drafts.length ? 'No introductions match these filters.' : 'No introductions yet.<br>Keep your first one intentional.'}</div>`;
}

function renderEditor() {
  state.dirty = false;
  byId('factsConfirmed').checked = false;
  byId('shareFacts').checked = false;
  renderReviews();
  const draft = state.drafts.find(item => item.id === state.selected);
  if (!draft) {
    byId('editorPane').innerHTML = `<div class="editor-empty"><span class="empty-symbol">${icon('mail')}</span><span class="eyebrow">A CLEAN SLATE, A GOOD START</span><h3>Good conversations<br>begin with a little care.</h3><p>${state.contacts.some(contact => !contact.suppressed) ? 'Choose a welcome contact and a relevant role. Your profile will supply the facts, not the fiction.' : 'Add a welcome recruiting contact, then write an introduction that sounds like you.'}</p><button class="button primary" data-action="${state.contacts.some(contact => !contact.suppressed) ? 'new-draft' : 'add-contact'}">${state.contacts.some(contact => !contact.suppressed) ? 'Create your first introduction' : 'Add your first contact'}${icon('arrow')}</button></div>`;
    return;
  }
  const suppressed = draft.status === 'suppressed';
  const approved = draft.status === 'approved';
  const blocked = suppressed ? 'This address is suppressed. Editing, approval and downloads are blocked.' : draft.status === 'rejected' ? 'Rejected. Edit and save the message to return it to review.' : '';
  const consent = draft.address_type === 'consented_personal' ? `<div class="approved-note">Explicit personal-address permission: ${escapeHtml(draft.consent_note)} ${externalLink(draft.permission_url, 'Review evidence')}</div>` : '';
  byId('editorPane').innerHTML = `<div class="editor-heading"><div><span class="eyebrow">INDIVIDUAL INTRODUCTION</span><h3>${escapeHtml(draft.company)} · ${escapeHtml(draft.role)}</h3><small>Revision ${draft.revision} · ${draft.contact_kind === 'team' ? 'Team' : 'Recruiting'} enquiry</small></div><div>${badge(draft.status)}</div></div><form class="message-form" id="editorForm"><div class="header-fields"><div class="address-line"><span>To</span><span class="recipient-value">${escapeHtml(draft.recipient_email)}</span></div><label class="address-line"><span>From</span><input name="sender_email" type="email" value="${escapeHtml(draft.sender_email)}" required maxlength="254" aria-label="Sender email" ${suppressed ? 'disabled' : ''}></label><label class="address-line"><span>Name</span><input name="sender_name" value="${escapeHtml(draft.sender_name)}" maxlength="200" aria-label="Sender display name" ${suppressed ? 'disabled' : ''}></label><div class="address-line"><span>Source</span>${externalLink(draft.source_url, 'Review contact source')}</div>${draft.role_url ? `<div class="address-line"><span>Role</span>${externalLink(draft.role_url, 'Review listing')}</div>` : ''}</div><label class="subject-line"><span>SUBJECT</span><input name="subject" required maxlength="200" value="${escapeHtml(draft.subject)}" ${suppressed ? 'disabled' : ''}></label><label><span class="sr-only">Message body</span><textarea name="body" class="message-body" required maxlength="20000" ${suppressed ? 'disabled' : ''}>${escapeHtml(draft.body)}</textarea></label><div class="editor-footnote"><span id="saveStatus">Saved locally · ${readableDate(draft.updated_at)}</span><span>Plain text · ${draft.export_count} downloads</span></div></form><div class="approval-panel">${consent}${approved ? '<div class="approved-note">You approved this exact revision. Downloading creates a local email draft, not a sent message.</div>' : ''}${blocked ? `<div class="approved-note blocked-note">${blocked}</div>` : ''}${!approved && !suppressed && draft.status !== 'rejected' ? '<label class="checkbox-label"><input type="checkbox" id="reviewedCheckbox"><span>I reviewed this exact message, sender and recipient, and checked the recruiting source or explicit career-enquiry permission.</span></label>' : ''}<div class="editor-actions"><div><button type="button" class="button secondary" id="saveDraftButton" disabled>Save changes</button>${approved ? `<button type="button" class="button primary" id="downloadButton">${icon('download')}Download .eml</button>` : `<button type="button" class="button primary" id="approveButton" disabled>${icon('check')}Approve draft</button>`}</div><button type="button" class="button ghost" id="rejectButton" ${suppressed || draft.status === 'rejected' ? 'disabled' : ''}>Reject draft</button></div></div>`;
  byId('editorForm').addEventListener('input', () => {
    state.dirty = true;
    byId('factsConfirmed').checked = false;
    byId('shareFacts').checked = false;
    renderReviews();
    byId('saveStatus').textContent = 'Unsaved changes · approval will reset';
    byId('saveDraftButton').disabled = false;
    if (byId('reviewedCheckbox')) byId('reviewedCheckbox').checked = false;
    if (byId('approveButton')) byId('approveButton').disabled = true;
    if (byId('downloadButton')) byId('downloadButton').disabled = true;
  });
  byId('editorForm').addEventListener('submit', event => { event.preventDefault(); saveDraft(); });
  byId('reviewedCheckbox')?.addEventListener('change', event => { byId('approveButton').disabled = state.dirty || !event.target.checked; });
  byId('saveDraftButton').addEventListener('click', saveDraft);
  byId('approveButton')?.addEventListener('click', () => decideDraft('approve'));
  byId('rejectButton').addEventListener('click', () => decideDraft('reject'));
  byId('downloadButton')?.addEventListener('click', downloadDraft);
}

function renderReviews() {
  byId('refinementStatus').textContent = state.refinement.message || 'Cloud unavailable; local layout only.';
  const draft = state.drafts.find(item => item.id === state.selected);
  const blocked = state.pending || state.dirty || !draft || ['rejected', 'suppressed'].includes(draft.status);
  byId('localRefineButton').disabled = blocked || !byId('factsConfirmed').checked;
  byId('cloudRefineButton').disabled = blocked || !byId('factsConfirmed').checked || !byId('shareFacts').checked || !state.refinement.available;
  byId('reviewQueue').innerHTML = state.reviews.filter(review => review.draft_id === state.selected).map(review => {
    const current = review.revision === draft?.revision && !['rejected', 'suppressed'].includes(draft?.status);
    return `<article class="review-card"><h3>${review.mode === 'cloud' ? 'Gemini constrained layout' : 'Local deterministic layout · not AI'} · ${escapeHtml(review.status)}</h3><p>Source revision ${review.revision}${review.error_code ? ' · ' + escapeHtml(review.error_code) : ''}</p>${review.status === 'pending' ? '<p>Request in progress or interrupted. No background retry. Discard to unlock a new request.</p>' : ''}${review.body ? `<details><summary>Compare protected wording before applying</summary><h4>Current saved body</h4><pre>${escapeHtml(draft?.body)}</pre><h4>Proposal</h4><pre>${escapeHtml(review.body)}</pre></details>` : ''}<p class="small muted">${(review.events || []).map(event => escapeHtml(event.status)).join(' → ')}</p><div class="editor-actions">${review.status === 'ready' ? `<button class="button secondary" data-review="${escapeHtml(review.id)}" data-review-action="apply" ${blocked || !current ? 'disabled' : ''}>Apply as unapproved revision</button>` : ''}${['pending', 'ready', 'failed', 'stale'].includes(review.status) ? `<button class="button ghost" data-review="${escapeHtml(review.id)}" data-review-action="discard" ${state.pending ? 'disabled' : ''}>Discard proposal</button>` : ''}</div></article>`;
  }).join('') || '<p>No refinement proposals for this introduction.</p>';
}

async function requestRefinement(mode) {
  if (state.pending || state.dirty || !byId('factsConfirmed').checked) return;
  const draft = state.drafts.find(item => item.id === state.selected);
  if (!draft) return;
  state.pending = true;
  byId('editorForm').querySelectorAll('input, textarea').forEach(element => { element.disabled = true; });
  renderReviews();
  try {
    const review = await post(`/drafts/${draft.id}/refine`, { revision: draft.revision, mode, facts_confirmed: true, share_facts: byId('shareFacts').checked });
    await refresh();
    toast(`Layout ${review.status}. Existing draft unchanged until you apply and reapprove.`);
  } catch (error) { toast(error.message, true); }
  finally {
    state.pending = false;
    const suppressed = state.drafts.find(item => item.id === state.selected)?.status === 'suppressed';
    byId('editorForm')?.querySelectorAll('input, textarea').forEach(element => { element.disabled = suppressed; });
    renderReviews();
  }
}

async function decideReview(reviewId, action) {
  if (state.pending || state.dirty) return;
  const review = state.reviews.find(item => item.id === reviewId);
  if (!review || (action === 'apply' && !window.confirm('Apply this protected-block proposal? Review and approve the new revision separately; no email is sent.'))) return;
  state.pending = true;
  renderReviews();
  try {
    await post(`/reviews/${review.id}/decide`, { revision: review.revision, action });
    await refresh();
    toast(action === 'apply' ? 'Applied without approval. Review the new revision before downloading.' : 'Proposal discarded.');
  } catch (error) { toast(error.message, true); }
  finally { state.pending = false; renderReviews(); }
}

function renderContacts() {
  const search = byId('contactSearch').value.toLowerCase().trim();
  const contacts = state.contacts.filter(contact => `${contact.company} ${contact.email}`.toLowerCase().includes(search));
  byId('contactGrid').innerHTML = contacts.length ? contacts.map(contact => `<article class="contact-card"><div class="contact-card-top"><span class="company-avatar">${escapeHtml(contact.company[0]?.toUpperCase())}</span>${contact.suppressed ? badge('suppressed') : `<span class="status-badge status-approved">${contact.address_type === 'consented_personal' ? 'Explicit permission' : 'Recruiting contact'}</span>`}</div><h3>${escapeHtml(contact.company)}</h3><p class="contact-email">${escapeHtml(contact.email)}</p><div class="contact-provenance"><span>${contact.source_type === 'published' ? 'Published source' : 'Supplied contact'} · Not automatically verified</span><p>${escapeHtml(contact.source_note || 'Review the source before you approve any introduction.')}</p>${externalLink(contact.source_url, 'Contact source')}${contact.address_type === 'consented_personal' ? `<p>${escapeHtml(contact.consent_note)}</p>${externalLink(contact.permission_url, 'Career-enquiry permission')}` : ''}</div><div class="contact-card-actions"><button class="button secondary" data-new-for="${escapeHtml(contact.id)}" ${contact.suppressed ? 'disabled' : ''}>Write introduction${icon('arrow')}</button><button class="button ghost" data-suppress="${escapeHtml(contact.id)}" ${contact.suppressed ? 'disabled' : ''}>Suppress</button></div></article>`).join('') : `<div class="empty-card">${icon('users')}<h3>${state.contacts.length ? 'No matching contacts.' : 'Your library starts with trust.'}</h3><p>${state.contacts.length ? 'Try a different company or email address.' : 'Add a published recruiting address or an explicitly permitted career-enquiry contact. We never populate this library with guesses.'}</p>${state.contacts.length ? '' : `<button class="button primary" data-action="add-contact">Add your first contact${icon('plus')}</button>`}</div>`;
}

function renderSuppressions() {
  byId('suppressionList').innerHTML = state.suppressions.length ? state.suppressions.map(item => `<article class="suppression-row">${icon('shield')}<div><strong>${escapeHtml(item.email)}</strong><p>${escapeHtml(item.reason)}</p></div><span class="status-badge status-suppressed">Do not contact</span><time datetime="${escapeHtml(item.created_at)}">${readableDate(item.created_at)}</time></article>`).join('') : `<div class="empty-card">${icon('shield')}<h3>No suppression requests recorded.</h3><p>When someone asks not to be contacted, record their address here immediately. No contact needs to exist first.</p><button class="button secondary" data-action="suppress">Add a suppression${icon('plus')}</button></div>`;
}

function renderSources() {
  byId('sourceTotal').textContent = state.sources.length;
  byId('recruitingSources').innerHTML = state.sources.map(source => {
    const exists = state.contacts.some(contact => contact.email === source.email);
    const suppressed = state.suppressions.some(item => item.email === source.email);
    return `<article class="contact-card source-card"><div class="eyebrow">OFFICIAL CAREERS SOURCE · ${escapeHtml(readableDate(state.sourceReviewedAt))}</div><h3>${escapeHtml(source.company)}</h3><p class="contact-email">${escapeHtml(source.email)}</p><p class="source-context">${escapeHtml(source.invitation_summary)}</p><p class="source-context">${escapeHtml(source.role_context)}</p><ul class="source-warnings">${source.fit_warnings.map(warning => `<li>${escapeHtml(warning)}</li>`).join('')}</ul><div class="contact-card-actions">${externalLink(source.source_url, 'Review official invitation')}<button class="button secondary" data-source="${escapeHtml(source.id)}" ${exists || suppressed ? 'disabled' : ''}>${suppressed ? 'Suppressed' : exists ? 'In your library' : 'Review & add'}</button></div></article>`;
  }).join('');
}

function confirmDiscard() {
  return !state.dirty || window.confirm('Discard your unsaved message changes?');
}

function switchView(view) {
  const text = {
    drafts: ['Draft studio', 'Your next conversation starts here.', 'Personal introductions, grounded in your experience. Every word is yours to approve.'],
    contacts: ['Contact library', 'A smaller list. A better conversation.', 'Welcome contacts, clear provenance, and permission that means something.'],
    protection: ['Consent & protection', 'Good outreach knows when to stop.', 'Protect the recipient’s choice. Keep your workflow honest and your data private.'],
  };
  if (!text[view]) return;
  state.view = view;
  document.querySelectorAll('.view').forEach(element => { element.hidden = element.id !== `view-${view}`; });
  document.querySelectorAll('[data-view]').forEach(element => {
    const active = element.dataset.view === view;
    element.classList.toggle('active', active);
    if (active) element.setAttribute('aria-current', 'page'); else element.removeAttribute('aria-current');
  });
  [byId('breadcrumbCurrent').textContent, byId('pageTitle').textContent, byId('pageSubtitle').textContent] = text[view];
}

function openContact(source) {
  byId('contactForm').reset();
  byId('contactError').hidden = true;
  updatePermissionFields();
  if (source) {
    for (const field of ['company', 'email', 'source_url', 'source_note', 'source_type', 'address_type', 'contact_kind']) {
      byId('contactForm').elements[field].value = source[field];
    }
  }
  byId('contactDialog').showModal();
}

function updatePermissionFields() {
  const personal = byId('addressType').value === 'consented_personal';
  byId('personalEvidence').hidden = !personal;
  byId('consentNote').required = personal;
  byId('permissionUrl').required = personal;
}

function openDraft(contactId) {
  const contacts = state.contacts.filter(contact => !contact.suppressed);
  if (!contacts.length) { toast('Add a sourced, welcome contact before writing an introduction.'); openContact(); return; }
  byId('draftForm').reset();
  byId('draftError').hidden = true;
  byId('draftContact').innerHTML = contacts.map(contact => `<option value="${escapeHtml(contact.id)}">${escapeHtml(contact.company)} · ${escapeHtml(contact.email)}</option>`).join('');
  if (contactId) byId('draftContact').value = contactId;
  byId('draftDialog').showModal();
}

function openSuppression(contactId) {
  byId('suppressForm').reset();
  byId('suppressError').hidden = true;
  const contact = state.contacts.find(item => item.id === contactId);
  if (contact) byId('suppressForm').elements.email.value = contact.email;
  byId('suppressDialog').showModal();
}

async function submitDialog(event, path, dialogId, errorId, successMessage) {
  event.preventDefault();
  if (state.pending || !event.target.reportValidity()) return;
  state.pending = true;
  const button = event.target.querySelector('[type="submit"]');
  button.disabled = true;
  const data = Object.fromEntries(new FormData(event.target));
  delete data.attestation;
  try {
    const result = await post(path, data);
    if (path === '/drafts') { state.selected = result.id; switchView('drafts'); }
    state.dirty = false;
    byId(dialogId).close();
    await refresh();
    toast(successMessage);
  } catch (error) {
    if (byId(dialogId).open) {
      byId(errorId).textContent = error.message;
      byId(errorId).hidden = false;
    } else { connectionError(error); }
  } finally { state.pending = false; button.disabled = false; }
}

async function saveDraft() {
  if (state.pending || !byId('editorForm')?.reportValidity()) return;
  const draft = state.drafts.find(item => item.id === state.selected);
  if (!draft) return;
  state.pending = true;
  const data = Object.fromEntries(new FormData(byId('editorForm')));
  data.revision = draft.revision;
  byId('saveDraftButton').disabled = true;
  try {
    await post(`/drafts/${draft.id}/update`, data);
    state.dirty = false;
    await refresh();
    toast('Changes saved locally. Review and approve this new revision.');
  } catch (error) { toast(error.message, true); if (byId('saveDraftButton')) byId('saveDraftButton').disabled = false; }
  finally { state.pending = false; }
}

async function decideDraft(action) {
  if (state.pending) return;
  const draft = state.drafts.find(item => item.id === state.selected);
  if (!draft) return;
  if (action === 'approve' && (state.dirty || !byId('reviewedCheckbox')?.checked)) return;
  if (action === 'reject' && !confirmDiscard()) return;
  state.pending = true;
  try {
    await post(`/drafts/${draft.id}/${action}`, { revision: draft.revision });
    state.dirty = false;
    await refresh();
    toast(action === 'approve' ? 'Revision approved. You may download a draft; nothing has been sent.' : 'Draft rejected. No email was sent.');
  } catch (error) { toast(error.message, true); }
  finally { state.pending = false; }
}

async function downloadDraft() {
  if (state.pending || state.dirty) return;
  const draft = state.drafts.find(item => item.id === state.selected);
  if (!draft) return;
  state.pending = true;
  try {
    const blob = await api(`/api/outreach/drafts/${draft.id}/eml`, { asBlob: true });
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = `correspond-${draft.id}.eml`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 30000);
    await refresh();
    toast('Email draft downloaded. Nothing was sent.');
  } catch (error) { toast(error.message, true); }
  finally { state.pending = false; }
}

document.addEventListener('click', event => {
  if (state.pending) return;
  const button = event.target.closest('button');
  if (!button || button.disabled) return;
  if (button.dataset.review) decideReview(button.dataset.review, button.dataset.reviewAction);
  if (button.dataset.view) switchView(button.dataset.view);
  if (button.dataset.close) byId(button.dataset.close).close();
  if (button.dataset.action === 'add-contact' && confirmDiscard()) openContact();
  if (button.dataset.action === 'new-draft' && confirmDiscard()) openDraft();
  if (button.dataset.action === 'suppress' && confirmDiscard()) openSuppression();
  if (button.dataset.newFor && confirmDiscard()) openDraft(button.dataset.newFor);
  if (button.dataset.suppress && confirmDiscard()) openSuppression(button.dataset.suppress);
  if (button.dataset.source && confirmDiscard()) {
    const source = state.sources.find(item => item.id === button.dataset.source);
    if (source) openContact(source);
  }
  if (button.dataset.draft && button.dataset.draft !== state.selected && confirmDiscard()) {
    state.selected = button.dataset.draft;
    renderDraftList();
    renderEditor();
  }
});
byId('draftSearch').addEventListener('input', renderDraftList);
byId('factsConfirmed').addEventListener('change', renderReviews);
byId('shareFacts').addEventListener('change', renderReviews);
byId('localRefineButton').addEventListener('click', () => requestRefinement('local'));
byId('cloudRefineButton').addEventListener('click', () => requestRefinement('cloud'));
byId('statusFilter').addEventListener('change', renderDraftList);
byId('contactSearch').addEventListener('input', renderContacts);
byId('addressType').addEventListener('change', updatePermissionFields);
byId('contactForm').addEventListener('submit', event => submitDialog(event, '/contacts', 'contactDialog', 'contactError', 'Contact stored locally with its provenance.'));
byId('draftForm').addEventListener('submit', event => submitDialog(event, '/drafts', 'draftDialog', 'draftError', 'Introduction drafted. Review the facts, wording and source before approval.'));
byId('suppressForm').addEventListener('submit', event => submitDialog(event, '/suppress', 'suppressDialog', 'suppressError', 'Address suppressed. New drafts, approval and downloads are blocked.'));
byId('refreshButton').addEventListener('click', async () => {
  if (state.pending || !confirmDiscard()) return;
  try { await refresh(); toast('Local workspace refreshed.'); } catch (error) { connectionError(error); }
});
window.addEventListener('beforeunload', event => { if (state.dirty || state.pending) { event.preventDefault(); event.returnValue = ''; } });
refresh().catch(connectionError);
