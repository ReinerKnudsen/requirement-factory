import { DECISIONS, compose, endOf, idAt, openIds, parse, prepare, progress, setValue } from './answer.js';
import { createChat } from './chat.js';
import { composeNotes, highlight, noteFromSelection, rangeOf } from './notes.js';
import { openPoints, splitReport, uiDecision } from './open.js';
import { FINISHED, PHASES, TAKES_NOTES, UI_DESIGN, doubts, isBlocked, stepOf } from './phases.js';
import { collapsible, el, richText } from './text.js';
import { UI_DOCUMENT, createUiDraft } from './ui-draft.js';

const $ = id => document.getElementById(id);
const REFRESH_MS = 30_000;

let overview = null;
let feature = null;          // the feature of the selected tab, as /api/features/<nr> returns it
let pbis = null;             // its PBIs, as /api/features/<nr>/pbis returns them; null while loading
let entries = {};            // what its ids stand for, as /api/features/<nr>/entries returns it
let uiDraft = null;          // its UI draft, as /api/features/<nr>/ui returns it; null while loading
let pbisLoaded = null;       // resolves when `pbis` is there
let notes = [];              // notes on marked passages that are not sent yet
let chatOpen = false;        // the left side shows the overarching chat instead of the dialog
const DOCUMENTS = ['draft', 'pbis', 'ui-draft', 'open'];
let confirmMissing = false;  // the person pressed send once although answers are missing
let sending = false;
let noticeOverride = '';

// --- server and local storage ------------------------------------------------
async function api(path, body) {
  const options = body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  let response;
  try {
    response = await fetch('/api/' + path, options || {});
  } catch {
    throw Error('Die Klärungs-UI läuft nicht mehr. Starte sie im Terminal neu; dein Text bleibt erhalten.');
  }
  const data = await response.json();
  if (!response.ok) throw Object.assign(Error(data.error), { status: response.status });
  return data;
}

const store = {
  read: name => localStorage.getItem(`${overview.project} ${name}`) ?? '',
  write: (name, value) => localStorage.setItem(`${overview.project} ${name}`, value),
};
const answerKey = ref => `answer ${ref}`;
const notesKey = ref => `notes ${ref}`;

function showError(error) {
  $('error').textContent = error?.message ?? '';
  $('error').hidden = !error;
}

// --- finished features ---------------------------------------------------------
const showsFinished = () => localStorage.getItem('show finished') === 'true';
const visibleFeatures = () => overview.features.filter(f => showsFinished() || f.phase !== FINISHED);

function renderFinishedChoice() {
  const count = overview.connected ? overview.features.filter(f => f.phase === FINISHED).length : 0;
  $('finished-choice').hidden = !count;
  $('finished-label').textContent = `Abgeschlossene zeigen (${count})`;
  $('show-finished').checked = showsFinished();
  $('only-finished').hidden = !count;
}

// --- loading -----------------------------------------------------------------
async function refresh() {
  try {
    overview = await api('overview');
    showError(null);
  } catch (error) {
    return showError(error);
  }
  $('setup').hidden = overview.connected;
  $('tabs').hidden = !overview.connected;
  renderFinishedChoice();
  $('start-feature').hidden = !overview.startable?.length;
  if (!overview.connected) {
    $('workspace').hidden = $('empty').hidden = true;
    return renderSetup();
  }
  if (location.hash === '#chat' && !chatOpen && overview.features.length) openChat();
  else if (location.hash !== '#chat') chatOpen = false;
  const wanted = Number(location.hash.slice(1)) || feature?.ref;
  const features = chatOpen ? overview.features : visibleFeatures();
  // Beside the chat the right side may show any issue the answer refers to, also one without a phase.
  const kept = chatOpen && feature && !features.some(f => f.ref === feature.ref) ? feature : null;
  const selected = kept ?? features.find(f => f.ref === wanted) ?? features.find(f => f.open) ?? features[0];
  $('empty').hidden = Boolean(selected);
  $('workspace').hidden = !selected;
  if (selected && (selected.ref !== feature?.ref || selected.version !== feature.version)) await open(selected.ref);
  else if (selected) loadPbis();
  showSide();
  renderTabs();
}

async function open(ref) {
  try {
    const loaded = await api(`features/${ref}`);
    const switched = feature?.ref !== ref;
    if (switched) noticeOverride = '';
    feature = loaded;
    confirmMissing = false;
    if (!chatOpen) history.replaceState(null, '', `#${ref}`);
    renderFeature(switched);
    renderTabs();
    showSide();
    pbisLoaded = loadPbis();
  } catch (error) {
    showError(error);
  }
}

// --- overarching chat ------------------------------------------------------------
const notesOf = ref => (ref === feature?.ref ? notes : JSON.parse(store.read(notesKey(ref)) || '[]'));
const issueOf = ref => [...overview.features, ...overview.startable].find(f => f.ref === ref);

const chat = createChat({
  api,
  titleOf: ref => issueOf(ref)?.title ?? '',
  whyNot: ref => (TAKES_NOTES[issueOf(ref)?.phase] ? '' : 'In dieser Phase bearbeitet niemand Anmerkungen.'),
  hasNote: (ref, note) => notesOf(ref).some(n => n.place === note.place && n.quote === note.quote),
  takeNote(ref, note) {
    if (ref === feature.ref) return changeNotes([...notes, note]);
    store.write(notesKey(ref), JSON.stringify([...notesOf(ref), note]));
    return showSource({ ref, file: null, id: null }, note);
  },
  showSource,
});

/** Show a source of the chat on the right: the concept, or one PBI, at the entry with this id. */
async function showSource({ ref, file, id, dialog }, note = null) {
  if (dialog) return openFeature(ref);
  if (feature.ref !== ref) await open(ref);
  if (feature.ref !== ref) return;
  await pbisLoaded;
  showDraft(true);
  if (note) {
    showDocument(note.document === UI_DOCUMENT ? 'ui-draft' : note.document.startsWith('PBI-') ? 'pbis' : 'draft');
    return showPassage(note);
  }
  showDocument(file ? 'pbis' : 'draft');
  if (file && pbis?.files.some(f => f.name === file)) showFile(file);
  const root = file ? [...$('pbis').querySelectorAll('details')].find(node => node.dataset.file === file) : $('draft');
  if (!id || !root) return;
  const mentions = [...root.querySelectorAll('strong, .item, td:first-child, .assumption-head, .text > div, .section > div')]
    .filter(node => new RegExp(`${id}(?![\\d-]*\\d)`).test(node.textContent));
  const isEntry = ({ textContent }) => textContent.startsWith(id) || textContent.trimEnd().endsWith(`(${id})`);
  const entry = mentions.find(isEntry) ?? mentions[0];
  if (!entry) return;
  reveal(entry);
  entry.scrollIntoView({ block: 'center' });
}

const uiDraftView = createUiDraft({
  onNote: note => TAKES_NOTES[feature.phase] && !$('note-dialog').open && editNote(note),
  onWide: wide => $('workspace').classList.toggle('ui-draft-wide', wide),
});

function openChat() {
  chatOpen = true;
  history.replaceState(null, '', '#chat');
  chat.open().catch(showError);
  showSide();
  renderTabs();
  $('chat-question').focus();
}

/** Left: dialog or chat. Beside the chat the right side names the feature it belongs to. */
function showSide() {
  $('talk').hidden = chatOpen;
  $('chat').hidden = !chatOpen;
  $('pane-feature').hidden = !chatOpen || !feature;
  if (!feature) return;
  const count = notes.length === 1 ? ', 1 Anmerkung noch nicht gesendet' : notes.length ? `, ${notes.length} Anmerkungen noch nicht gesendet` : '';
  $('pane-feature').textContent = `#${feature.ref} ${feature.title}${count}`;
}

function openFeature(ref) {
  chatOpen = false;
  return open(ref);
}

// --- setup -------------------------------------------------------------------
function renderSetup() {
  const repository = overview.project.split('/').at(-1);
  const page = el('a', { href: overview.token_page, target: '_blank', rel: 'noopener noreferrer', textContent: 'Token-Seite öffnen' });
  const steps = overview.connector === 'github'
    ? [[page, '. Name, Ablaufdatum und das Recht „Issues: Read and write“ sind schon eingetragen.'],
       [`Wähle unter „Repository access“ den Punkt „Only select repositories“ und dort ${repository}. So gilt der Token nur für dieses Projekt.`],
       ['Klicke auf „Generate token“ und kopiere den Wert. GitHub zeigt ihn nur einmal.'],
       ['Füge ihn hier ein.']]
    : [[page, '. Name und Berechtigung „api“ sind schon eingetragen; GitLab braucht sie, um Kommentare zu schreiben.'],
       ['Lege ein Ablaufdatum fest, erstelle den Token und kopiere den Wert. GitLab zeigt ihn nur einmal.'],
       ['Füge ihn hier ein.']];
  $('setup-steps').replaceChildren(...steps.map(step => el('li', {}, ...step)));
  $('token-file').textContent = overview.token_file;
  $('token-rejected').hidden = !overview.token_rejected;
  $('token-rejected').textContent = `${overview.connector === 'github' ? 'GitHub' : 'GitLab'} nimmt deinen bisherigen Token nicht mehr an, vermutlich ist er abgelaufen. Lege hier einen neuen an. Angefangene Texte bleiben erhalten.`;
}

// --- tabs --------------------------------------------------------------------
function renderTabs() {
  const focused = document.activeElement?.closest('[role=tab]')?.dataset.ref;
  const chatTab = el('button', { className: 'tab', textContent: 'Übergreifend', onclick: openChat, hidden: !overview.features.length });
  chatTab.setAttribute('role', 'tab');
  chatTab.setAttribute('aria-selected', chatOpen);
  chatTab.dataset.ref = 'chat';
  $('tabs').replaceChildren(chatTab, ...visibleFeatures().map(f => {
    const selected = !chatOpen && f.ref === feature?.ref;
    const tab = el('button', { className: 'tab', onclick: () => openFeature(f.ref) },
      el('span', { className: 'tab-number', textContent: `#${f.ref}` }),
      el('span', { textContent: f.title }),
      f.open ? el('span', { className: 'count', textContent: f.open, title: `${f.open} offen` }) : null);
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-selected', selected);
    tab.dataset.ref = f.ref;
    return tab;
  }));
  if (focused) $('tabs').querySelector(`[data-ref="${focused}"]`)?.focus();
  const total = overview.features.reduce((sum, f) => sum + f.open, 0);
  document.title = total ? `(${total}) Klärung` : 'Klärung';
}

// --- ids, assumptions, contributions -------------------------------------------
const assumption = id => feature.assumptions.find(a => a.id === id);
const statusClass = status => ({ offen: 'open', bestätigt: 'confirmed', abgelehnt: 'rejected' })[status] ?? 'settled';

function idNode(id, text) {
  const known = assumption(id);
  const isOpen = openIds(feature).includes(id);
  const className = `id ${known ? statusClass(known.status) : isOpen ? 'open' : 'settled'}`;
  const title = known ? `${known.id}, ${known.status}: ${known.text}` : '';
  return isOpen
    ? el('button', { type: 'button', className, title, textContent: text, onclick: () => writeAt(id) })
    : entries[id]
      ? el('button', { type: 'button', className, title: title || 'Nachschlagen', textContent: text, onclick: () => lookUp(id) })
      : el('span', { className, title, textContent: text });
}

/** An id such as R-07 or DEP-12: a click shows what it stands for. `inFile` is the file that shows the text. */
const refNodeIn = inFile => (id, defined) => (!entries[id] || defined && entries[id].file === inFile ? id
  : el('button', { type: 'button', className: 'ref', title: 'Nachschlagen', textContent: id, onclick: () => lookUp(id) }));
const refNode = refNodeIn(null);

let lookedUp = [];  // ids shown in the open dialog, for the way back

function lookUp(id) {
  if (!$('entry-dialog').open) lookedUp = [];
  lookedUp.push(id);
  showEntry();
}

function showEntry() {
  const id = lookedUp.at(-1);
  const { text, file, ref } = entries[id];
  $('entry-title').textContent = id;
  $('entry-text').replaceChildren(richText(text, { idNode, refNode }));
  $('entry-origin').textContent = ref ? `Aus ${file}, #${ref} ${issueOf(ref)?.title ?? ''}` : `Aus ${file}, gilt für alle Features`;
  $('entry-back').hidden = lookedUp.length < 2;
  $('entry-show').hidden = !ref || !issueOf(ref);
  $('entry-show').onclick = () => {
    $('entry-dialog').close();
    showSource({ ref, file, id }).catch(showError);
  };
  if (!$('entry-dialog').open) $('entry-dialog').showModal();
}

function decisions(id) {
  if (assumption(id)?.status !== 'offen') return null;
  const row = el('div', { className: 'decisions' }, ...DECISIONS.map(({ label, value }) => {
    const button = el('button', { type: 'button', textContent: label, onclick: () => decide(id, value) });
    button.setAttribute('aria-label', `${id} ${label.toLowerCase()}`);
    button.dataset.value = value.trim();
    return button;
  }));
  row.dataset.decision = id;
  return row;
}

function contribution(c) {
  const placed = new Set();
  const after = id => {
    if (placed.has(id) || assumption(id)?.contribution !== c.id) return null;
    placed.add(id);
    return decisions(id);
  };
  const [report, forAssistants] = c.assistant ? splitReport(c.body) : [c.body, ''];
  const body = el('div', { className: 'text' }, richText(report, { idNode, refNode, after }));
  if (forAssistants) {
    body.append(el('details', { className: 'protocol' }, el('summary', { textContent: 'Für die Assistenten' }),
      richText(forAssistants, { idNode, refNode })));
  }
  const rest = feature.assumptions.filter(a => a.contribution === c.id && a.status === 'offen' && !placed.has(a.id));
  const when = new Date(c.created_at).toLocaleString('de-DE', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
  const card = el('article', { className: c.assistant ? 'contribution' : 'contribution person' },
    el('header', {}, el('strong', { textContent: c.assistant ? 'Assistent' : c.author }), el('time', { textContent: when })),
    body, ...rest.map(a => el('div', { className: 'loose' }, idNode(a.id, a.id), decisions(a.id))));
  card.dataset.ids = [...feature.questions.filter(q => q.open && q.contribution === c.id),
    ...feature.assumptions.filter(a => a.status === 'offen' && a.contribution === c.id)].map(x => x.id).join(' ');
  return card;
}

/** Contributions the RE can skip stand folded in their place. */
function withFoldedProtocol(contributions) {
  const nodes = [];
  let folded = [];
  const fold = () => {
    if (!folded.length) return;
    const count = folded.length === 1 ? 'Ein Beitrag' : `${folded.length} Beiträge`;
    nodes.push(el('details', { className: 'protocol' },
      el('summary', { textContent: `${count} aus der Arbeit der Assistenten` }), ...folded.map(contribution)));
    folded = [];
  };
  for (const c of contributions) {
    if (c.protocol) folded.push(c);
    else {
      fold();
      nodes.push(contribution(c));
    }
  }
  fold();
  return nodes;
}

function renderContributions() {
  const earlier = feature.contributions.slice(0, feature.current_from);
  const current = feature.contributions.slice(feature.current_from);
  const nodes = withFoldedProtocol(current);
  if (earlier.length) {
    const details = el('details', { className: 'earlier' },
      el('summary', { textContent: earlier.length === 1 ? 'Einen früheren Beitrag zeigen' : `${earlier.length} frühere Beiträge zeigen` }));
    details.addEventListener('toggle', () => {
      if (details.open && details.children.length === 1) details.append(...withFoldedProtocol(earlier));
    });
    nodes.unshift(details);
  }
  if (feature.waiting_for_assistant && !feature.open) nodes.push(el('p', { className: 'waiting', textContent: waitingText() }));
  if (!feature.contributions.length) nodes.push(el('p', { className: 'waiting', textContent: 'Noch keine Beiträge. Der Analyst stellt seine Fragen hier.' }));
  $('contributions').replaceChildren(...nodes);
}

function waitingText() {
  const active = ['RE-Analyse', 'RE-Design', UI_DESIGN].includes(feature.phase);
  if (feature.next_phase === 'RE-Umfang-bestaetigt' && !active) return 'Keine offenen Fragen. Passt der Entwurf, gib ihn oben mit „Umfang bestätigen“ frei.';
  if (!active) return 'Keine offenen Fragen.';
  return overview.starts_automatically
    ? 'Der Assistent ist am Zug. Neue Beiträge erscheinen hier von selbst.'
    : 'Der Assistent ist am Zug. Beauftrage in deiner Session die Fortsetzung; neue Beiträge erscheinen hier von selbst.';
}

// --- answer --------------------------------------------------------------------
const field = $('answer');

function changeAnswer(text, id) {
  field.value = text;
  field.focus({ preventScroll: true });
  const caret = id ? endOf(text, id) : text.length;
  field.setSelectionRange(caret, caret);
  scrollFieldTo(caret);
  answerChanged();
}

function scrollFieldTo(position) {
  // A textarea cannot scroll to a character, so measure the text before it in a copy.
  const copy = field.cloneNode();
  copy.removeAttribute('id');
  copy.className = 'measure';
  copy.style.width = `${field.clientWidth}px`;
  copy.value = field.value.slice(0, position);
  field.after(copy);
  const bottom = copy.scrollHeight;
  copy.remove();
  if (bottom > field.scrollTop + field.clientHeight || bottom < field.scrollTop + 40) field.scrollTop = bottom - field.clientHeight / 2;
}

function writeAt(id) {
  const text = parse(field.value).some(part => part.id === id) ? field.value : setValue(field.value, id, '');
  changeAnswer(text, id);
}

function decide(id, value) {
  changeAnswer(setValue(field.value, id, value), id);
}

/** What gets sent: the answers, then the notes. */
const message = () => [compose(field.value), composeNotes(notes)].filter(Boolean).join('\n\n');

function answerChanged() {
  store.write(answerKey(feature.ref), field.value);
  confirmMissing = false;
  noticeOverride = '';
  renderProgress();
  highlightCurrent();
}

function renderProgress() {
  const ids = openIds(feature);
  const { answered, unfinished } = progress(field.value, feature);
  const questions = ids.filter(id => id.startsWith('F'));
  $('chips').replaceChildren(...ids.map(id => {
    const chip = el('button', { type: 'button', className: `chip ${answered.has(id) ? 'done' : ''}`, textContent: id, onclick: () => writeAt(id) });
    chip.setAttribute('aria-label', `${id}, ${answered.has(id) ? 'beantwortet' : 'noch ohne Antwort'}`);
    chip.dataset.id = id;
    return chip;
  }));
  const values = new Map(parse(field.value).map(part => [part.id, part.value.trim()]));
  for (const row of document.querySelectorAll('[data-decision]')) {
    for (const button of row.children) {
      button.setAttribute('aria-pressed', (values.get(row.dataset.decision) ?? '').startsWith(button.dataset.value));
    }
  }

  const text = message();
  const missing = ids.filter(id => !answered.has(id) && !unfinished.has(id));
  const auto = overview.starts_automatically;
  let notice = '';
  if (unfinished.size) notice = `Bei ${[...unfinished].join(', ')} fehlt noch die Begründung oder Änderung.`;
  else if (confirmMissing) notice = `Noch ohne Antwort: ${missing.join(', ')}.${auto ? ' Nach dem Senden beginnt sofort die nächste Runde.' : ''}`;
  else if (text && feature.phase === 'RE-Analyse' && !notes.length && !/^F\d+\.\d+/m.test(text)) notice = 'Ohne Fragen-ID wie „F1.1:“ am Zeilenanfang erkennt der Analyst das nicht als Antwort.';
  else if (text && feature.phase === 'RE-Umfang-zur-Sichtung') {
    notice = overview.review_comment_starts
      ? 'Dein Kommentar holt das Feature zurück in die Analyse. Passt alles, nutze oben „Umfang bestätigen“.'
      : 'In der Sichtung startet ein Kommentar keine neue Runde. Passt alles, nutze oben „Umfang bestätigen“.';
  }
  else if (ids.length) notice = missing.length ? `${ids.length - missing.length} von ${ids.length} beantwortet` : 'Alles beantwortet.';
  else if (feature.phase === 'RE-Design' && auto) notice = 'Dein Kommentar startet eine Überarbeitung der Ausarbeitung.';
  else if (feature.phase === UI_DESIGN && auto) notice = 'Dein Kommentar startet eine Überarbeitung des UI-Entwurfs.';
  $('notice').textContent = noticeOverride || notice;
  $('notice').classList.toggle('warn', confirmMissing || unfinished.size > 0);
  $('keep-editing').hidden = !confirmMissing;
  $('send').textContent = confirmMissing ? 'Trotzdem senden' : 'Antwort senden';
  $('send').disabled = sending || !text || unfinished.size > 0;
  field.placeholder = questions.length ? '' : 'Freier Kommentar zu diesem Feature';
  return { text, missing };
}

function highlightCurrent() {
  const id = document.activeElement === field ? idAt(field.value, field.selectionStart) : null;
  for (const chip of $('chips').children) chip.classList.toggle('current', chip.dataset.id === id);
  for (const card of $('contributions').querySelectorAll('article')) {
    const current = Boolean(id) && card.dataset.ids.split(' ').includes(id);
    if (current && !card.classList.contains('current')) card.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    card.classList.toggle('current', current);
  }
}

async function send(event) {
  event.preventDefault();
  const { text, missing } = renderProgress();
  if (sending || !text) return;
  if (missing.length && !confirmMissing) {
    confirmMissing = true;
    return renderProgress();
  }
  const { ref, contributions } = feature;
  sending = true;
  renderProgress();
  try {
    await api(`features/${ref}/answer`, { text, last_seen: contributions.at(-1)?.id ?? null });
    store.write(answerKey(ref), '');
    store.write(notesKey(ref), '');
    if (feature.ref === ref) {
      field.value = '';
      notes = [];
      await open(ref);
      noticeOverride = 'Gesendet.';
    }
    showError(null);
  } catch (error) {
    showError(error);
    if (error.status === 409 && feature.ref === ref) await open(ref);
  } finally {
    sending = false;
    renderProgress();
  }
  overview = await api('overview').catch(() => overview);
  if (!overview.connected) return refresh();  // the token was rejected
  renderTabs();
}

// --- documents: concept and PBIs -----------------------------------------------------------------------
function renderDraft() {
  const nodes = [];
  if (feature.request) {
    nodes.push(asDocument('Anliegen', el('details', { className: 'request', open: !feature.draft }, el('summary', { textContent: 'Anliegen' }),
      el('div', { className: 'text' }, richText(feature.request, { idNode, refNode })))));
  }
  const concept = [feature.draft
    ? el('div', { className: 'text' }, richText(feature.draft, { idNode, refNode, draft: true }))
    : el('p', { className: 'waiting', textContent: 'Noch kein Entwurf. Der Analyst legt ihn mit der ersten Fragerunde an.' })];
  if (feature.assumptions.length) {
    concept.push(el('h2', { textContent: 'Annahmen' }), el('ul', { className: 'assumptions' }, ...feature.assumptions.map(a =>
      el('li', {}, el('div', { className: 'assumption-head' }, idNode(a.id, a.id),
        el('span', { className: `status ${statusClass(a.status)}`, textContent: a.status })),
      el('p', { textContent: a.text }),
      a.answer && !/^((ist|sind) )?bestätigt$/i.test(a.answer) ? el('p', { className: 'said', textContent: `Deine Antwort: ${a.answer}` }) : null))));
  }
  $('draft').replaceChildren(...nodes, asDocument('Konzept', el('div', {}, ...concept)));
}

function asDocument(name, node) {
  node.dataset.document = name;
  return node;
}

async function loadPbis() {
  const { ref } = feature;
  const [loaded, found, draft] = await Promise.all([
    api(`features/${ref}/pbis`).catch(error => ({ files: [], error: error.message })),
    api(`features/${ref}/entries`).catch(() => entries),
    api(`features/${ref}/ui`).catch(() => uiDraft),
  ]);
  if (ref !== feature.ref) return;
  if (JSON.stringify(draft) !== JSON.stringify(uiDraft)) {
    uiDraft = draft;
    renderUiDraft();
    renderNextStep();
  }
  const newEntries = JSON.stringify(found) !== JSON.stringify(entries);
  if (!newEntries && pbis && JSON.stringify(loaded) === JSON.stringify(pbis)) return;
  pbis = loaded;
  entries = found;
  if (newEntries) {  // the texts on screen now know more ids
    const scroll = [$('contributions').scrollTop, $('draft').scrollTop];
    renderContributions();
    renderDraft();
    renderProgress();
    [$('contributions').scrollTop, $('draft').scrollTop] = scroll;
  }
  renderPbis();
  renderOpen();
  renderNotes();
}

const OPEN_SECTIONS = ['Ergebnis und Nutzen', 'Akzeptanzkriterien'];  // all others open on demand

function renderPbis() {
  $('usage').textContent = pbis?.usage ? `Verbrauch: ${pbis.usage}` : '';
  const files = pbis?.files ?? [];
  const isPbi = file => file.name.startsWith('PBI-');
  const count = files.filter(isPbi).length;
  $('show-pbis').textContent = count ? `PBIs (${count})` : 'PBIs';
  if (!files.length) {
    const text = !pbis ? 'Die PBIs werden geladen.' : pbis.error ?? (pbis.outdated
      ? 'Der aktuelle Stand lässt sich nicht aus Git holen. Prüfe im Terminal, ob „git fetch“ in diesem Ordner funktioniert.'
      : 'Noch keine PBIs. Der Requirements Designer schreibt sie, wenn du den Umfang bestätigt hast.');
    return $('pbis').replaceChildren(el('p', { className: 'waiting', textContent: text }));
  }
  const keyOf = (file, section = '') => `${file}#${section}`;
  const wasOpen = new Map([...$('pbis').querySelectorAll('details')].map(node =>
    [keyOf(node.closest('[data-file]').dataset.file, node.dataset.section), node.open]));
  const when = new Date(pbis.date).toLocaleString('de-DE', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
  const fileNode = (label, path) => files.some(file => file.name === path)
    ? el('button', { type: 'button', className: 'quiet file', textContent: label, onclick: () => showFile(path) }) : label;
  const scroll = $('pbis').scrollTop;
  $('pbis').replaceChildren(
    el('p', { className: 'hint', textContent: `${pbis.accepted ? 'Angenommene Fassung' : 'Entwurf des Requirements Designers'} vom ${when}.${pbis.outdated ? ' Ein neuerer Stand lässt sich gerade nicht aus Git holen.' : ''}` }),
    ...files.map((file, index) => {
      const text = richText(file.text, { idNode, fileNode, refNode: refNodeIn(file.name) });
      const body = !isPbi(file) ? text : collapsible(text, {
        intro: 'Stand', isOpen: section => wasOpen.get(keyOf(file.name, section)) ?? OPEN_SECTIONS.includes(section) });
      const name = file.title.match(/^PBI-\d[\d-]*/)?.[0] ?? file.title;
      const node = asDocument(name, el('details', { className: isPbi(file) ? 'pbi' : 'pbi extra', open: wasOpen.get(keyOf(file.name)) ?? index === 0 },
        el('summary', { textContent: file.title }), el('div', { className: 'text' }, body)));
      node.dataset.file = file.name;
      return node;
    }));
  $('pbis').scrollTop = scroll;
}

/** The tab exists only once there is a draft; the choice of the RE is kept for features that have one. */
function renderUiDraft() {
  uiDraftView.render(feature.ref, uiDraft, Boolean(TAKES_NOTES[feature.phase]));
  $('show-ui-draft').hidden = !uiDraft?.files.length;
  showDocument(localStorage.getItem('document') ?? 'draft', false);
}

/** Everything still open, by who has to act. It is read anew every time, so settled points disappear by themselves. */
function renderOpen() {
  const readme = pbis?.files.find(file => file.name === 'README.md')?.text;
  const points = openPoints(readme);
  const asked = openIds(feature).map(id => {
    const text = feature.questions.find(q => q.id === id)?.title ?? assumption(id)?.text ?? '';
    return el('li', {}, idNode(id, id), ' ', ...richText(text, { idNode, refNode }).childNodes);
  });
  const written = list => list.map(text => el('li', { className: 'text' }, richText(text, { idNode, refNode })));
  const group = (title, hint, items) => (items.length
    ? [el('h2', { textContent: title }), el('p', { className: 'hint', textContent: hint }), el('ul', { className: 'points' }, ...items)] : []);
  const nodes = [
    ...group('Wartet auf deine Antwort', 'Ein Klick auf die Kennung springt ins Antwortfeld.', asked),
    ...group('Musst du noch klären', 'Das blockiert den nächsten Schritt nicht.', written(points.re)),
    ...group('Erledigen die Assistenten', 'Hier musst du nichts tun.', written(points.factory)),
    ...group('Noch nicht zugeordnet', 'Der Requirements Designer hat nicht angegeben, wer sich darum kümmert.', written(points.other)),
  ];
  const count = asked.length + points.re.length + points.other.length;
  $('show-open').textContent = count ? `Offen (${count})` : 'Offen';
  $('open').replaceChildren(...(nodes.length ? nodes : [el('p', { className: 'waiting', textContent: 'Nichts offen.' })]));
}

/** Open every collapsed part around `node`, so that it can be seen. */
function reveal(node) {
  for (let part = node.closest('details'); part; part = part.parentElement.closest('details')) part.open = true;
}

function showFile(name) {
  const node = [...$('pbis').querySelectorAll('details')].find(details => details.dataset.file === name);
  node.open = true;
  node.scrollIntoView();
}

function showDocument(name, remember = true) {
  if (!DOCUMENTS.includes(name)) name = 'draft';
  if (remember) localStorage.setItem('document', name);
  if (name === 'ui-draft' && $('show-ui-draft').hidden) name = 'draft';
  for (const id of DOCUMENTS) {
    $(id).hidden = id !== name;
    $(`show-${id}`).setAttribute('aria-selected', id === name);
  }
  if (name !== 'ui-draft') uiDraftView.setWide(false);
}

// --- notes on marked passages ----------------------------------------------------------
function renderNotes() {
  $('notes').hidden = !notes.length;
  $('notes').replaceChildren(...notes.map(note => {
    const lost = note.quote && note.document !== UI_DOCUMENT && !rangeOf(note) && (pbis || ['Konzept', 'Anliegen'].includes(note.document));
    const show = el('button', { type: 'button', className: 'note-place', textContent: note.place, title: note.quote, onclick: () => showPassage(note) });
    const edit = el('button', { type: 'button', className: 'quiet', textContent: 'Ändern', onclick: () => editNote(note) });
    const remove = el('button', { type: 'button', className: 'quiet', textContent: 'Entfernen', onclick: () => changeNotes(notes.filter(n => n !== note)) });
    edit.setAttribute('aria-label', `Anmerkung zu ${note.place} ändern`);
    remove.setAttribute('aria-label', `Anmerkung zu ${note.place} entfernen`);
    return el('li', {}, el('div', {}, show, lost ? el('span', { className: 'hint', textContent: ' Die Stelle ist im aktuellen Text nicht zu finden.' }) : null,
      el('p', { textContent: note.comment })), edit, remove);
  }));
  highlight(notes);
}

function changeNotes(changed) {
  notes = changed;
  store.write(notesKey(feature.ref), notes.length ? JSON.stringify(notes) : '');
  renderNotes();
  confirmMissing = false;
  noticeOverride = '';
  renderProgress();
  showSide();
}

function editNote(note) {
  const { ref } = feature;
  $('note-place').textContent = note.place;
  $('note-quote').textContent = note.quote;
  $('note-comment').value = note.comment ?? '';
  $('note-reader').textContent = TAKES_NOTES[feature.phase]
    ? `Geht mit „Antwort senden“ an das Issue und wird ${TAKES_NOTES[feature.phase]} bearbeitet.` : '';
  $('note-form').onsubmit = () => {
    const changed = { ...note, comment: $('note-comment').value.trim() };
    if (changed.comment && feature.ref === ref) changeNotes(notes.includes(note) ? notes.map(n => (n === note ? changed : n)) : [...notes, changed]);
  };
  $('note-dialog').showModal();
  $('note-comment').focus();
}

function showPassage(note) {
  if (note.document === UI_DOCUMENT) {
    showDraft(true);
    return showDocument('ui-draft');
  }
  const range = rangeOf(note);
  if (!range) return;
  const start = range.startContainer.parentElement;
  showDraft(true);
  showDocument(start.closest('#pbis') ? 'pbis' : 'draft');
  reveal(start);
  start.scrollIntoView({ block: 'center' });
}

let marking = false;  // the mouse button is still down: a button now would be in the way

function offerNote() {
  const selection = getSelection();
  const note = feature && TAKES_NOTES[feature.phase] && !marking && !$('note-dialog').open ? noteFromSelection(selection) : null;
  $('add-note').hidden = !note;
  if (!note) return;
  const box = selection.getRangeAt(0).getBoundingClientRect();
  const pane = $('draft-pane').getBoundingClientRect();
  $('add-note').style.left = `${Math.max(pane.left + 8, Math.min(box.left, innerWidth - 130))}px`;
  $('add-note').style.top = `${Math.max(pane.top + 8, box.top > pane.top + 90 ? box.top - 44 : Math.min(box.bottom + 8, innerHeight - 50))}px`;
  $('add-note').onclick = () => {
    selection.removeAllRanges();
    editNote(note);
  };
}

function showDraft(visible) {
  $('workspace').classList.toggle('draft-hidden', !visible);
  $('toggle-draft').textContent = visible ? 'Ausblenden' : 'Konzept, PBIs und Offenes einblenden';
  $('toggle-draft').setAttribute('aria-expanded', visible);
  localStorage.setItem('draft visible', visible);
}

// --- label steps -----------------------------------------------------------------------
function renderNextStep() {
  const step = stepOf(feature, uiDraft);
  $('next-step').hidden = !step;
  $('next-step').textContent = step ? step.action : '';
}

function openStepDialog() {
  const step = stepOf(feature, uiDraft);
  const reasons = doubts(feature, openIds(feature), Boolean(message()));
  $('step-title').textContent = `${step.action}: ${feature.title}`;
  $('step-effect').textContent = step.effect;
  $('step-consequence').textContent = overview.starts_automatically ? step.automatic : step.manual;
  // Accepting the elaboration confirms this line too, and with it whether the UI-Designer starts.
  const decision = feature.phase === 'RE-Design' ? uiDecision(pbis?.files.find(file => file.name === 'README.md')?.text) : '';
  $('step-ui').hidden = !decision;
  $('step-ui').textContent = `${decision} ${decision.startsWith('UI: nötig') ? 'Der UI-Designer beginnt danach.' : 'Der UI-Designer beginnt deshalb nicht.'} Passt das nicht, schreib es als Kommentar.`;
  $('step-doubts').replaceChildren(...reasons.map(textContent => el('li', { textContent })));
  $('step-doubts').hidden = !reasons.length;
  $('step-label').textContent = feature.next_phase;
  $('step-confirm').textContent = step.action;
  $('step-confirm').disabled = isBlocked(feature, openIds(feature));
  // Confirm exactly what is on screen now, even if a refresh changes the feature meanwhile.
  const { ref, next_phase: phase, version } = feature;
  $('step-confirm').onclick = () => setPhase($('step-dialog'), ref, phase, version);
  $('step-dialog').showModal();
}

function openStartDialog() {
  $('start-effect').textContent = overview.starts_automatically
    ? 'Der Analyst liest das Issue und stellt seine ersten Fragen. Gesetzt wird das Label RE-Eingang.'
    : 'Gesetzt wird das Label RE-Eingang. Den Analysten startet dein lokaler Dispatcher oder du in deiner Session.';
  $('start-list').replaceChildren(...overview.startable.map(({ ref, title, version }) => {
    const button = el('button', { className: 'secondary', textContent: 'Analyse starten',
      onclick: () => setPhase($('start-dialog'), ref, 'RE-Eingang', version) });
    button.setAttribute('aria-label', `Analyse starten für ${title}`);
    return el('li', {}, el('span', { textContent: `#${ref}  ${title}` }), button);
  }));
  $('start-dialog').showModal();
}

async function setPhase(dialog, ref, phase, version) {
  const buttons = [...dialog.querySelectorAll('button')];
  buttons.forEach(button => { button.disabled = true; });
  let failure = null;
  try {
    await api(`features/${ref}/phase`, { phase, version });
    history.replaceState(null, '', `#${ref}`);
  } catch (error) {
    failure = error;
  }
  buttons.forEach(button => { button.disabled = false; });
  dialog.close();
  await refresh();
  if (failure) showError(failure);
}

// --- feature view ------------------------------------------------------------------
function renderFeature(switched) {
  $('title').textContent = feature.title;
  $('phase').textContent = PHASES[feature.phase] ?? 'Ohne RE-Phase';
  $('source').href = feature.url;
  $('source').textContent = overview.connector === 'github' ? 'In GitHub öffnen' : 'In GitLab öffnen';
  const scroll = [$('contributions').scrollTop, $('draft').scrollTop];
  if (switched) {
    pbis = null;
    uiDraft = null;
    entries = {};
    notes = JSON.parse(store.read(notesKey(feature.ref)) || '[]');
    $('pbis').replaceChildren();
    renderPbis();
    renderUiDraft();
  }
  renderContributions();
  renderDraft();
  renderNextStep();
  renderOpen();
  renderNotes();
  [$('contributions').scrollTop, $('draft').scrollTop] = switched ? [0, 0] : scroll;

  const before = switched ? store.read(answerKey(feature.ref)) : field.value;
  const caret = field.selectionStart;
  const prepared = prepare(before, openIds(feature));
  if (switched || parse(before).filter(p => p.id).map(p => p.id).join() !== parse(prepared).filter(p => p.id).map(p => p.id).join()) {
    field.value = prepared;
    if (switched) field.scrollTop = 0;
    else field.setSelectionRange(caret, caret);
  }
  renderProgress();
  highlightCurrent();
}

// --- height of the answer field ------------------------------------------------------
function setAnswerHeight(pixels) {
  const height = Math.round(Math.min(Math.max(pixels, 150), innerHeight * 0.7));
  document.documentElement.style.setProperty('--answer-height', `${height}px`);
  localStorage.setItem('answer height', height);
}

function setUpDivider() {
  const divider = $('divider');
  const saved = Number(localStorage.getItem('answer height'));
  if (saved) setAnswerHeight(saved);
  divider.addEventListener('pointerdown', event => {
    divider.setPointerCapture(event.pointerId);
    divider.onpointermove = move => setAnswerHeight(innerHeight - move.clientY);
  });
  divider.addEventListener('lostpointercapture', () => { divider.onpointermove = null; });
  divider.addEventListener('keydown', event => {
    const step = { ArrowUp: 30, ArrowDown: -30 }[event.key];
    if (!step) return;
    event.preventDefault();
    setAnswerHeight($('answer-form').offsetHeight + step);
  });
}

// --- start ------------------------------------------------------------------------------
$('token-form').addEventListener('submit', async event => {
  event.preventDefault();
  try {
    await api('token', { token: $('token').value });
    $('token').value = '';
    feature = null;
    await refresh();
  } catch (error) {
    showError(error);
  }
});
$('show-finished').addEventListener('change', event => {
  localStorage.setItem('show finished', event.target.checked);
  refresh();
});
$('pane-feature').addEventListener('click', () => openFeature(feature.ref));
$('next-step').addEventListener('click', openStepDialog);
$('step-cancel').addEventListener('click', () => $('step-dialog').close());
$('start-feature').addEventListener('click', openStartDialog);
$('start-cancel').addEventListener('click', () => $('start-dialog').close());
$('toggle-draft').addEventListener('click', () => showDraft($('workspace').classList.contains('draft-hidden')));
$('show-draft').addEventListener('click', () => showDocument('draft'));
$('show-pbis').addEventListener('click', () => showDocument('pbis'));
$('show-ui-draft').addEventListener('click', () => showDocument('ui-draft'));
$('show-open').addEventListener('click', () => showDocument('open'));
$('entry-close').addEventListener('click', () => $('entry-dialog').close());
$('entry-back').addEventListener('click', () => {
  lookedUp.pop();
  showEntry();
});
$('note-cancel').addEventListener('click', () => $('note-dialog').close());
// Keep the selection while the button is pressed.
$('add-note').addEventListener('pointerdown', event => event.preventDefault());
document.addEventListener('selectionchange', offerNote);
$('draft-pane').addEventListener('pointerdown', () => { marking = true; });
for (const end of ['pointerup', 'pointercancel']) {
  addEventListener(end, () => {
    marking = false;
    setTimeout(offerNote);  // after the browser has updated the selection
  });
}
$('draft-pane').addEventListener('scroll', offerNote, true);
$('answer-form').addEventListener('submit', send);
$('keep-editing').addEventListener('click', () => {
  confirmMissing = false;
  const { missing } = renderProgress();
  writeAt(missing[0]);
});
field.addEventListener('input', answerChanged);
field.addEventListener('blur', highlightCurrent);
document.addEventListener('selectionchange', () => document.activeElement === field && highlightCurrent());
addEventListener('hashchange', refresh);
document.addEventListener('visibilitychange', () => document.hidden || refresh());
setInterval(() => document.hidden || sending || refresh(), REFRESH_MS);

showDraft(localStorage.getItem('draft visible') !== 'false');
showDocument(localStorage.getItem('document') ?? 'draft', false);
setUpDivider();
refresh();
