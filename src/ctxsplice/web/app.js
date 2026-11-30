'use strict';
const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name="ctxsplice-token"]').content;
let selectedFile = null;
let revision = 0;
let busy = false;
let downloadable = false;
let resetPending = Promise.resolve();
let previewData = null;
let page = 0;
let selectedConversationIds = new Set();
let currentFiltered = [];
const pageSize = 50;
const headers = () => ({'X-CtxSplice-Token': token});
const error = message => { $('error-box').textContent = message; $('error-box').hidden = !message; };

function progress(stage) {
  for (let i = 1; i <= 3; i++) {
    $(`step-${i}`).className = i < stage ? 'done' : i === stage ? 'current' : '';
    if (i === stage) $(`step-${i}`).setAttribute('aria-current', 'step');
    else $(`step-${i}`).removeAttribute('aria-current');
  }
}
function invalidate() {
  invalidateMigration();
  revision++;
  downloadable = false;
  $('results').hidden = true;
  $('download-button').disabled = true;
  progress(selectedFile ? 2 : 1);
  if (selectedFile) $('file-status').textContent = 'Settings changed. Preview again to update your export.';
}
function choose(file) {
  if (busy) return;
  migrationChoices = {};
  error('');
  invalidate();
  selectedFile = null;
  if (file) {
    const format = file.name.split('.').pop().toLowerCase();
    const limit = format === 'zip' ? 8 * 1024 * 1024 * 1024 : 256 * 1024 * 1024;
    if (!['zip', 'json'].includes(format)) error('Please choose a .zip or .json export.');
    else if (file.size === 0 || file.size > limit) error('This file is empty or exceeds the supported size limit.');
    else selectedFile = file;
  }
  $('file-title').textContent = selectedFile ? selectedFile.name : 'Drop your export here';
  $('file-description').textContent = selectedFile ? `${(selectedFile.size / 1024).toLocaleString(undefined, {maximumFractionDigits: 1})} KiB · Ready to preview` : 'Choose a file or drop it here';
  $('file-status').textContent = selectedFile ? 'Selected locally. Nothing processed yet.' : 'Your original archive stays untouched.';
  $('clear-button').hidden = !selectedFile;
  $('preview-button').disabled = !selectedFile;
  progress(selectedFile ? 2 : 1);
  resetPending = fetch('/api/reset', {method: 'POST', headers: headers()}).catch(() => {});
}
$('archive-input').addEventListener('change', e => choose(e.target.files[0]));
$('clear-button').addEventListener('click', () => { $('archive-input').value = ''; choose(null); });
const dropzone = $('dropzone');
for (const event of ['dragenter', 'dragover']) dropzone.addEventListener(event, e => {e.preventDefault(); if (!busy) dropzone.classList.add('dragover');});
for (const event of ['dragleave', 'drop']) dropzone.addEventListener(event, e => {e.preventDefault(); dropzone.classList.remove('dragover');});
dropzone.addEventListener('drop', e => {
  if (e.dataTransfer.files.length !== 1) return error('Choose one archive at a time.');
  choose(e.dataTransfer.files[0]);
});
for (const id of ['redact-toggle', 'mapping-input', 'policy-input']) {
  $(id).addEventListener('input', () => {invalidate(); error('');});
}
$('load-map-button').addEventListener('click', () => $('mapping-file').click());
$('mapping-file').addEventListener('change', async e => {
  const file = e.target.files[0];
  if (!file || busy) return;
  try {
    if (file.size > 16000) throw new Error('Project mapping file is too large. Keep it under 16,000 bytes.');
    const text = await file.text();
    const mapping = JSON.parse(text);
    if (mapping === null || typeof mapping !== 'object' || Array.isArray(mapping)) throw new Error('Project mapping must be a JSON object.');
    if (encodeURIComponent(JSON.stringify({mapping})).length > 15000) throw new Error('Project mapping is too large for the local configuration limit.');
    $('mapping-input').value = JSON.stringify(mapping, null, 2);
    invalidate(); error('');
    $('map-status').textContent = 'Project map loaded. Preview again to apply its names and associations.';
  } catch (e) {
    error(e instanceof SyntaxError ? 'This project map is not valid JSON.' : e.message);
  } finally { e.target.value = ''; }
});
function setBusy(value) {
  busy = value;
  for (const id of ['archive-input', 'redact-toggle', 'candidate-toggle', 'mapping-input', 'policy-input', 'clear-button', 'demo-button', 'load-map-button', 'mapping-file']) $(id).disabled = value;
  $('preview-button').disabled = value || !selectedFile;
  $('preview-button').classList.toggle('loading', value);
  $('preview-label').textContent = value ? 'Processing on your machine…' : 'Preview migration';
  $('preview-button').setAttribute('aria-busy', String(value));
}
function readConfig() {
  let mapping, privacy;
  try { mapping = JSON.parse($('mapping-input').value || '{}'); }
  catch { throw new Error('Project mapping is not valid JSON. Check the advanced settings.'); }
  try { privacy = $('policy-input').value.trim() ? JSON.parse($('policy-input').value) : $('redact-toggle').checked ? {} : {patterns: []}; }
  catch { throw new Error('Privacy policy is not valid JSON. Check the advanced settings.'); }
  const config = encodeURIComponent(JSON.stringify({mapping, privacy, candidate: $('candidate-toggle').checked}));
  if (config.length > 16000) throw new Error('Configuration is too large. Keep it under 16,000 encoded characters.');
  return config;
}
function renderPreview(data) {
  const r = data.report;
  $('stats').replaceChildren();
  for (const [count, label] of [[r.output_conversations, 'Conversations ready'], [r.redactions, 'Text matches redacted'], [r.duplicates, 'Duplicates removed'], [r.excluded, 'Conversations excluded']]) {
    const block = document.createElement('div'); block.className = 'stat';
    const number = document.createElement('strong'); number.textContent = count.toLocaleString();
    const caption = document.createElement('span'); caption.textContent = label;
    block.append(number, caption); $('stats').append(block);
  }
  previewData = data;
  $('connected-panel').hidden = false;
  selectedConversationIds = new Set(data.conversations.map(c => c.id));
  page = 0;
  $('project-filter').replaceChildren();
  for (const [value, text] of [['all', 'All conversations'], ['none', 'No exported project association'], ...data.source_projects.map(p => [p.id, `${p.name || p.label} · ${p.count} conversations`])]) {
    const option = document.createElement('option'); option.value = value; option.textContent = text;
    $('project-filter').append(option);
  }
  $('conversation-search').value = '';
  const linked = data.conversations.filter(c => c.source_project !== null).length;
  $('project-summary').textContent = `${data.source_projects.length} source project references · ${linked} linked conversations · ${data.conversations.length - linked} without an exported project link`;
  renderConversations();
  $('result-warnings').replaceChildren();
  for (const warning of [...r.warnings, `${r.unmapped} conversations have no project mapping. They are retained in the export.`]) {
    const p = document.createElement('p'); p.textContent = warning; $('result-warnings').append(p);
  }
  downloadable = true;
  updateSelectionSummary();
  $('results').hidden = false;
  progress(3);
  $('file-status').textContent = 'Preview complete. Your original archive is unchanged.';
  $('results').focus({preventScroll: true});
  $('results').scrollIntoView({behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth', block: 'start'});
}
function renderConversations() {
  if (!previewData) return;
  const selected = $('project-filter').value;
  const query = $('conversation-search').value.trim().toLocaleLowerCase();
  $('project-reference').textContent = selected !== 'all' && selected !== 'none' ? `Exported source project ID: ${selected}` : '';
  const filtered = previewData.conversations.filter(c =>
    (selected === 'all' || (selected === 'none' ? c.source_project === null : c.source_project === selected)) &&
    c.title.toLocaleLowerCase().includes(query));
  currentFiltered = filtered;
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  page = Math.min(page, pages - 1);
  const visible = filtered.slice(page * pageSize, (page + 1) * pageSize);
  const sourceLabels = new Map(previewData.source_projects.map(p => [p.id, p.label]));
  const names = new Map(previewData.projects.map(p => [p.id, p.name]));
  $('conversation-list').replaceChildren();
  for (const c of visible) {
    const row = document.createElement('tr');
    const selectionCell = document.createElement('td');
    const checkbox = document.createElement('input'); checkbox.type = 'checkbox';
    checkbox.checked = selectedConversationIds.has(c.id);
    checkbox.setAttribute('aria-label', `Include ${c.title || 'Untitled'}`);
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) selectedConversationIds.add(c.id); else selectedConversationIds.delete(c.id);
      updateSelectionSummary();
    });
    selectionCell.append(checkbox); row.append(selectionCell);
    const project = c.project !== null ? names.get(c.project) || c.project : c.source_project !== null ? `${sourceLabels.get(c.source_project)} · name unavailable` : 'No exported project association';
    for (const value of [c.title || 'Untitled', c.messages, c.branches, project]) {
      const cell = document.createElement('td'); cell.textContent = value; row.append(cell);
    }
    if (c.source_project) row.lastChild.title = c.source_project;
    $('conversation-list').append(row);
  }
  if (!visible.length) {
    const row = document.createElement('tr'), cell = document.createElement('td');
    cell.colSpan = 5; cell.textContent = 'No conversations match this selection. Check your filters or privacy exclusions.';
    row.append(cell); $('conversation-list').append(row);
  }
  $('result-count').textContent = `${filtered.length} matching · ${previewData.report.output_conversations} total · ${previewData.files} preview files`;
  $('page-label').textContent = `Page ${page + 1} of ${pages}`;
  $('previous-page').disabled = page === 0;
  $('next-page').disabled = page + 1 >= pages;
  updateSelectionSummary();
}
function updateSelectionSummary() {
  if (!previewData) return;
  migrationSelectionChanged();
  const chosen = previewData.conversations.filter(c => selectedConversationIds.has(c.id));
  const linked = chosen.filter(c => c.source_project !== null).length;
  $('selection-summary').textContent = `${chosen.length} selected for download · ${linked} project-linked · ${chosen.length - linked} without a source project link`;
  $('download-button').textContent = `Download ${chosen.length} conversations`;
  $('download-button').disabled = !downloadable || chosen.length === 0;
}
$('select-project-linked').addEventListener('click', () => {
  selectedConversationIds = new Set(previewData.conversations.filter(c => c.source_project !== null).map(c => c.id));
  renderConversations();
});
$('select-all').addEventListener('click', () => {selectedConversationIds = new Set(previewData.conversations.map(c => c.id)); renderConversations();});
$('clear-all').addEventListener('click', () => {selectedConversationIds.clear(); renderConversations();});
$('select-filtered').addEventListener('click', () => {for (const c of currentFiltered) selectedConversationIds.add(c.id); renderConversations();});
$('clear-filtered').addEventListener('click', () => {for (const c of currentFiltered) selectedConversationIds.delete(c.id); renderConversations();});
for (const id of ['project-filter', 'conversation-search']) $(id).addEventListener('input', () => {page = 0; renderConversations();});
$('previous-page').addEventListener('click', () => {page--; renderConversations();});
$('next-page').addEventListener('click', () => {page++; renderConversations();});
$('preview-button').addEventListener('click', async () => {
  if (!selectedFile || busy) return;
  error('');
  try {
    const config = readConfig();
    invalidate(); const started = revision;
    setBusy(true);
    await resetPending;
    const response = await fetch('/api/preview', {method: 'POST', headers: {...headers(), 'Content-Type': 'application/octet-stream', 'X-CtxSplice-Format': selectedFile.name.split('.').pop().toLowerCase(), 'X-CtxSplice-Config': config}, body: selectedFile});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not preview this archive.');
    if (started === revision) renderPreview(data);
  } catch (e) { error(e instanceof TypeError ? 'Cannot reach CtxSplice. Check that the local server is still running.' : e.message); }
  finally { setBusy(false); }
});
$('download-button').addEventListener('click', async () => {
  if (!downloadable) return;
  $('download-button').disabled = true;
  try {
    let folderMap = null;
    try { folderMap = $('folder-map-input').value.trim() ? JSON.parse($('folder-map-input').value) : null; }
    catch { throw new Error('Open WebUI folder mapping must be valid JSON.'); }
    const response = await fetch('/api/export', {method:'POST', headers:{...headers(), 'Content-Type':'application/json'}, body:JSON.stringify({conversation_ids:[...selectedConversationIds], candidate:$('candidate-toggle').checked, folder_map:folderMap})});
    if (!response.ok) { const data = await response.json(); throw new Error(data.error || 'Could not prepare selected export.'); }
    const url = URL.createObjectURL(await response.blob());
    const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'ctxsplice-export.zip';
    document.body.append(anchor); anchor.click(); anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    updateSelectionSummary();
  } catch (e) { error(e.message); $('error-box').scrollIntoView({block: 'center'}); }
  finally { updateSelectionSummary(); }
});
$('demo-button').addEventListener('click', async () => {
  try {
    const response = await fetch('/demo.json');
    if (!response.ok) throw new Error('Sample could not be loaded.');
    choose(new File([await response.blob()], 'sample-conversations.json', {type: 'application/json'}));
    $('upload-heading').scrollIntoView({block: 'center', behavior: 'smooth'});
  } catch { error('Could not load the sample. Check that the local server is running.'); }
});
function view(guide) {
  $('studio-view').hidden = guide; $('guide-view').hidden = !guide;
  $('studio-tab').classList.toggle('active', !guide); $('guide-tab').classList.toggle('active', guide);
  for (const id of ['studio-tab','guide-tab']) $(id).removeAttribute('aria-current');
  $(guide ? 'guide-tab' : 'studio-tab').setAttribute('aria-current', 'page');
  $('breadcrumb').textContent = guide ? 'Field guide' : 'Migration studio';
  window.scrollTo({top: 0});
}
$('studio-tab').addEventListener('click', () => view(false));
$('guide-tab').addEventListener('click', () => view(true));
$('start-guide-button').addEventListener('click', () => view(true));
$('connected-guide-button').addEventListener('click', () => view(true));
$('guide-return-button').addEventListener('click', () => view(false));
progress(1);

// Connected mode is opt-in. The credential form submits natively to Python;
// JavaScript never reads the destination credential or stores it in web storage.
let migrationPlan = null;
let migrationChoices = {};
let migrationSelection = '';
let migrationRunning = false;
let migrationConnected = false;
$('destination-csrf').value = token;
function invalidateMigration() {
  migrationPlan = null;
  $('migration-review').hidden = true;
  $('migration-approve').checked = false;
  $('migration-execute').disabled = true;
}
function migrationSelectionChanged() {
  const signature = JSON.stringify([...selectedConversationIds].sort());
  if (signature !== migrationSelection) {
    migrationSelection = signature; invalidateMigration();
    $('migration-audit-report').disabled = true;
    $('audit-status').textContent = 'Audit results apply to their saved selection. Run a new audit after changing selection or configuration.';
  }
}
async function migrationRequest(path, body) {
  const response = await fetch('/api/migration/' + path, body === undefined ? {headers:headers()} :
    {method:'POST', headers:{...headers(),'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Connected migration request failed.');
  return data;
}
async function refreshConnection(attempt=0) {
  try {
    const state = await migrationRequest('status');
    migrationConnected = state.connected;
    $('migration-options').hidden = !state.connected;
    $('connection-status').textContent = state.connected ? `Connected · Open WebUI ${state.version} · destination ${state.identity.slice(0,12)}` : state.error || 'Not connected.';
    $('migration-manifest').disabled = !state.connected;
    if (!state.connected && !state.error && attempt < 10) setTimeout(()=>refreshConnection(attempt+1),500);
  } catch (e) {error(e.message);}
}
$('destination-form').addEventListener('submit', () => {
  migrationChoices = {};
  migrationConnected = false;
  $('migration-options').hidden = true;
  invalidateMigration();
  $('connection-status').textContent = 'Testing destination authentication and folder discovery…';
  $('connection-result').hidden = false;
  // Native submission serializes the form before the next task. Clear its visible
  // password control without ever retrieving the password value in this script.
  setTimeout(() => {$('destination-credential').value = ''; refreshConnection();},250);
});
$('disconnect-button').addEventListener('click', async () => {
  try {
    await migrationRequest('disconnect', {});
    migrationConnected = false; invalidateMigration();
    $('migration-options').hidden = true;
    $('destination-credential').value = '';
    $('connection-status').textContent = 'Disconnected. Backend credential cleared.';
  } catch(e) {error(e.message);}
});
for (const id of ['create-folders','allow-unmapped','request-reimport']) $(id).addEventListener('change',invalidateMigration);
function approveMigration() {
  $('migration-execute').disabled = migrationRunning || !migrationPlan?.ready || !$('migration-approve').checked ||
    (migrationPlan.counts.reimports > 0 && !$('reimport-confirm').checked);
}
$('migration-approve').addEventListener('change',approveMigration);
$('reimport-confirm').addEventListener('change',approveMigration);
$('migration-preview').addEventListener('click', async () => {
  if (!migrationConnected || migrationRunning) return;
  invalidateMigration(); error('');
  $('migration-preview').disabled = true;
  try {
    const ids = [...selectedConversationIds];
    const projects = new Set(previewData.conversations.filter(c=>selectedConversationIds.has(c.id)).map(c=>c.project));
    const choices = Object.fromEntries(Object.entries(migrationChoices).filter(([pid])=>projects.has(pid)));
    const data = await migrationRequest('plan', {conversation_ids:ids, folder_choices:choices,
      create_missing:$('create-folders').checked, allow_unmapped:$('allow-unmapped').checked,
      reimport:$('request-reimport').checked ? ids : []});
    migrationPlan = data.plan;
    const counts = migrationPlan.counts;
    $('migration-counts').textContent = `${counts.projects} projects · ${counts.conversations} chats · ${counts.create_folders} folders to create · ${counts.reuse_folders} to reuse · ${counts.imports} imports · ${counts.skipped_verified || 0} verified skips · ${counts.recoveries || 0} recoveries · ${counts.lossy_conversations || 0} documented lossy chats · ${counts.conflicts} conflicts · ${counts.unassigned} unassigned · ${counts.unsupported} unsupported`;
    $('migration-folders').replaceChildren();
    for (const operation of migrationPlan.folders) {
      const row = document.createElement('tr');
      const label = document.createElement('td'); label.textContent = `${operation.name || 'Unresolved'} · ${operation.project_id}`;
      const destination = document.createElement('td');
      const chooser = document.createElement('select'); chooser.setAttribute('aria-label',`Destination folder for ${operation.name || operation.project_id}`);
      for (const [value,text] of [['','Review automatic choice'],['create','Create missing folder'],...data.available_folders.map(f=>[f.id,`${f.name} · ${f.id}`])]) {
        const option = document.createElement('option'); option.value=value;option.textContent=text;chooser.append(option);
      }
      chooser.value = migrationChoices[operation.project_id] || operation.folder_id || (operation.action === 'create' ? 'create' : '');
      chooser.addEventListener('change',()=>{migrationChoices[operation.project_id]=chooser.value;invalidateMigration();});
      destination.append(chooser);
      const action = document.createElement('td'); action.textContent=`${operation.action}: ${operation.reason || ''}`;
      row.append(label,destination,action);$('migration-folders').append(row);
    }
    $('migration-conflicts').replaceChildren();
    for (const op of [...migrationPlan.folders,...migrationPlan.conversations].filter(o=>o.action==='conflict')) {
      const item=document.createElement('li'); item.textContent=`${op.project_id || op.conversation_id}: ${op.reason}`;$('migration-conflicts').append(item);
    }
    $('migration-recoveries').replaceChildren();
    for (const op of migrationPlan.conversations.filter(o => o.action === 'recover' || (o.verification?.transformations || []).length)) {
      const item = document.createElement('li');
      item.textContent = `${op.title || op.conversation_id}: ${op.action} existing chat ${op.destination_chat_id || ''}; no reimport. ` +
        (op.verification?.transformations || []).map(t => `Lossy ${t.removed_codepoint} removal: ${t.removed_count} at ${t.field}.`).join(' ');
      $('migration-recoveries').append(item);
    }
    $('reimport-confirm-label').hidden = counts.reimports === 0;
    $('reimport-confirm').checked = false;
    $('migration-review').hidden = false; approveMigration();
  } catch(e) {error(e.message);}
  finally {$('migration-preview').disabled=false;}
});
async function pollMigration() {
  try {
    const status = await migrationRequest('status');
    const stageCounts = status.totals || {};
    $('migration-progress').hidden=false;
    $('migration-progress').textContent = `Folder creations: ${stageCounts.folder_creation || 0} · Folder mappings: ${stageCounts.folder_mapping || 0} · Import attempts: ${stageCounts.import || 0} · Verification checks: ${stageCounts.verification || 0}`;
    $('migration-audit').disabled = !!status.running || !migrationConnected;
    if (status.running) {setTimeout(pollMigration,700);return;}
    migrationRunning=false; invalidateMigration();
    $('migration-preview').disabled=false;
    if (status.audit_report) {
      const audit = status.audit_report;
      const summary = audit.summary || {};
      $('audit-status').textContent = `Audit ${audit.status}. ${summary.verified ?? 0} of ${summary.selected ?? '?'} conversations verified; ${summary.folders_verified ?? 0} folders checked. Missing markers: ${summary.missing_markers ?? 'not established'}; duplicate markers: ${summary.duplicate_markers ?? 'not established'}; lossy conversations: ${summary.lossy_conversations ?? 0}. ` +
        (audit.error || (audit.errors || []).map(e => `${e.stage || 'verification'}: ${e.message}`).join(' '));
      for (const row of audit.conversations || []) {
        if (row.error) $('audit-status').textContent += `\n${row.title || row.conversation_id}: ${row.error.message}. Source: ${(row.source_ids || []).join(', ')}; destination: ${row.destination_chat_id || 'unresolved'}.`;
        for (const t of row.verification?.transformations || []) $('audit-status').textContent += `\n${row.title || row.conversation_id}: lossy removal of ${t.removed_count} ${t.removed_codepoint} at ${t.field}.`;
      }
      $('migration-audit-report').disabled = false;
    }
    if (status.report) {
      $('migration-progress').textContent += ` · ${status.report.status}. ${JSON.stringify(status.report.counts || {})}`;
      if (status.report.summary) $('migration-progress').textContent += ` · Verified: ${status.report.summary.verified}; unresolved: ${status.report.summary.unresolved}; remaining: ${status.report.summary.remaining}; lossy transformations: ${status.report.summary.lossy_conversations}.`;
      for (const row of status.report.conversations || []) {
        const verification = row.verification || {};
        if (row.status !== 'unknown' && !(verification.transformations || []).length) continue;
        $('migration-progress').textContent += `\n${row.title || row.conversation_id} · Source: ${(row.source_ids || []).join(', ')} · Destination: ${row.destination_chat_id || 'unresolved'}.`;
        for (const item of verification.mismatches || []) $('migration-progress').textContent += ` Mismatch: ${item.field}.`;
        for (const item of verification.transformations || []) $('migration-progress').textContent += ` Lossy destination transformation: ${item.removed_count} ${item.removed_codepoint} removed at ${item.field}.`;
        $('migration-progress').textContent += ` ${row.recovery_action || ''}`;
      }
      if (status.report.error) $('migration-progress').textContent += ` ${typeof status.report.error === 'string' ? status.report.error : status.report.error.message}`;
      $('migration-report').disabled=false;$('migration-manifest').disabled=false;
    }
  } catch(e) {migrationRunning=false;error(e.message);$('migration-preview').disabled=false;}
}
$('migration-execute').addEventListener('click',async()=>{
  if (!migrationPlan || !$('migration-approve').checked || migrationRunning) return;
  migrationRunning=true;approveMigration();$('migration-preview').disabled=true;
  try {
    await migrationRequest('execute',{plan_id:migrationPlan.plan_id,confirm_reimport:$('reimport-confirm').checked,batch_size:1});
    await pollMigration();
  } catch(e) {migrationRunning=false;error(e.message);approveMigration();$('migration-preview').disabled=false;}
});
for (const kind of ['report','manifest','audit-report']) $('migration-'+kind).addEventListener('click',async()=>{
  try {
    const data=await migrationRequest(kind);
    const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download='ctxsplice-migration-'+kind+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
  } catch(e) {error(e.message);}
});

$('migration-audit').addEventListener('click', async () => {
  if (!migrationConnected || migrationRunning || !selectedConversationIds.size) return;
  migrationRunning = true; invalidateMigration(); approveMigration();
  $('migration-preview').disabled = true; $('migration-audit').disabled = true;
  $('audit-status').textContent = 'Read-only audit running. No destination or checkpoint writes are requested.';
  try {
    await migrationRequest('audit', {conversation_ids: [...selectedConversationIds]});
    await pollMigration();
  } catch (e) {migrationRunning = false; $('migration-preview').disabled = false; $('migration-audit').disabled = false; error(e.message);}
});
