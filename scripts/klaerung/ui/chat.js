// The overarching chat: shows the conversation, links its sources to the documents on the right
// and turns suggestions of the AI into notes the RE can send.
import { el, richText } from './text.js';

const $ = id => document.getElementById(id);
const POLL_MS = 1000;
const SOURCE = /^(?:\.\/)?features\/(\d+)\/(konzept|dialog)\.md$|^(?:\.\/)?features\/(\d+)\/pbis\/([^/]+\.md)$/;
const EXAMPLES = [
  'Wo widersprechen sich die Entwürfe der Features?',
  'Welche Begriffe werden unterschiedlich verwendet?',
  'Welche Features warten auf Ergebnisse eines anderen?',
];

/** Where a link of the answer leads: {ref, file, id, dialog}; file is null for the concept. Null if it is no such link. */
export function sourceOf(label, path) {
  const match = path.replace(/#.*$/, '').match(SOURCE);
  if (!match) return null;
  return { ref: Number(match[1] ?? match[3]), file: match[4] ?? null, dialog: match[2] === 'dialog', id: label.match(/\b(?:AK|TF|DEP|AN)-\d[\d-]*/g)?.at(-1) ?? null };
}

/** A suggested note, written as "Feature: ... Stelle: ... Zitat: ... Text: ...", or null if a part is missing. */
export function suggestionOf(text) {
  const part = name => text.match(new RegExp(`^${name}:[ \\t]*(.*)$`, 'm'))?.[1].trim() ?? '';
  const ref = Number(part('Feature').replace('#', ''));
  const place = part('Stelle');
  const quote = part('Zitat').replace(/^[„"“]|[“"”]$/g, '');
  const comment = text.match(/^Text:[ \t]*([\s\S]*)$/m)?.[1].trim() ?? '';
  if (!ref || !place || !comment) return null;
  return { ref, note: { document: place.split(',')[0].trim(), place, start: 0, text: quote, quote, comment } };
}

/**
 * `showSource(source)` opens a source on the right, `takeNote(ref, note)` keeps a note for sending,
 * `whyNot(ref)` says why a feature takes no notes now, `hasNote(ref, note)` whether it was taken.
 */
export function createChat({ api, showSource, takeNote, whyNot, hasNote, titleOf }) {
  let shown = '';
  let timer = null;
  let state = null;
  const takenHere = new Set();  // also after sending, when the feature no longer lists the note

  const make = {
    idNode: (id, text) => text,
    fileNode(label, path) {
      const source = sourceOf(label, path);
      return source ? el('button', { type: 'button', className: 'quiet file', textContent: label, onclick: () => showSource(source) }) : label;
    },
    block(language, text) {
      const suggestion = language === 'anmerkung' ? suggestionOf(text) : null;
      return suggestion && suggestionNode(suggestion);
    },
  };

  function suggestionNode({ ref, note }) {
    const key = JSON.stringify([ref, note]);
    const taken = takenHere.has(key) || hasNote(ref, note);
    const obstacle = whyNot(ref);
    const button = el('button', { type: 'button', className: 'secondary', disabled: taken || Boolean(obstacle),
      textContent: taken ? 'Übernommen' : 'Als Anmerkung übernehmen',
      onclick: () => { takenHere.add(key); takeNote(ref, note); show(true); } });
    return el('div', { className: 'suggestion' },
      el('strong', { textContent: `Vorschlag für #${ref} ${titleOf(ref)}` }),
      el('p', { className: 'hint', textContent: note.place }),
      note.quote ? el('blockquote', { textContent: note.quote }) : null,
      el('p', { textContent: note.comment }),
      el('div', { className: 'suggestion-foot' }, button, obstacle && !taken ? el('span', { className: 'hint', textContent: obstacle }) : null));
  }

  const message = ({ role, text, stopped }) => el('article', { className: role === 'person' ? 'contribution person' : 'contribution' },
    el('header', {}, el('strong', { textContent: role === 'person' ? 'Du' : state.engine }), stopped ? el('span', { className: 'hint', textContent: 'abgebrochen' }) : null),
    el('div', { className: 'text' }, role === 'person' ? el('p', { className: 'question', textContent: text }) : richText(text, make)));

  function show(force = false) {
    const signature = JSON.stringify(state);
    if (!force && signature === shown) return;
    shown = signature;
    const list = $('chat-messages');
    const atEnd = list.scrollHeight - list.scrollTop - list.clientHeight < 60;
    const nodes = state.messages.map(message);
    if (state.busy) {
      if (state.partial) nodes.push(message({ role: 'assistant', text: state.partial }));
      nodes.push(el('p', { className: 'waiting', textContent: `${state.activity} …` }));
    }
    if (state.error) nodes.push(el('p', { className: 'chat-error', textContent: state.error }));
    if (!nodes.length) nodes.push(introduction());
    list.replaceChildren(...nodes);
    if (atEnd || state.messages.at(-1)?.role === 'person' && !state.partial) list.scrollTop = list.scrollHeight;
    $('chat-send').disabled = state.busy || !$('chat-question').value.trim();
    $('chat-stop').hidden = !state.busy;
    $('chat-reset').hidden = !state.messages.length;
  }

  const introduction = () => el('div', { className: 'introduction' },
    el('p', { textContent: `Frag über alle offenen Features hinweg. ${state.engine} liest dazu Konzepte, Dialoge, PBIs und Fachmodelle auf dem aktuellen Stand, auch die Entwürfe aus den Branches. Ändern kann der Chat nichts.` }),
    ...EXAMPLES.map(text => el('button', { type: 'button', className: 'secondary example', textContent: text, onclick: () => write(text) })));

  function write(text) {
    $('chat-question').value = text;
    $('chat-question').focus();
    $('chat-send').disabled = state.busy;
  }

  async function call(path, body) {
    clearTimeout(timer);
    try {
      state = await api(path, body);
      show();
    } catch (error) {
      if (state) {
        state = { ...state, error: error.message };
        show();
      }
      throw error;
    } finally {
      if (state?.busy) timer = setTimeout(() => call('chat').catch(() => {}), POLL_MS);
    }
  }

  async function ask(event) {
    event?.preventDefault();
    const text = $('chat-question').value.trim();
    if (!text || state?.busy) return;
    try {
      await call('chat', { text });
      $('chat-question').value = '';
      $('chat-send').disabled = true;
    } catch { /* the message is shown, the question stays in the field */ }
  }

  $('chat-form').addEventListener('submit', ask);
  $('chat-question').addEventListener('input', () => { $('chat-send').disabled = state?.busy || !$('chat-question').value.trim(); });
  $('chat-question').addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) ask(event);
  });
  $('chat-stop').addEventListener('click', () => call('chat/stop', {}).catch(() => {}));
  $('chat-reset').addEventListener('click', () => call('chat/reset', {}).catch(() => {}));

  return { open: () => call('chat') };
}
