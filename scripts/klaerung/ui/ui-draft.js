// The tab "UI-Entwurf": shows a page of the UI-Designer and turns a click on a component into a note.
//
// The page runs in a sandbox of its own (server.py) and only sends messages (annotate.js). Whatever
// arrives from there is text of a foreign page: it is shortened and shown as text, never as HTML.

export const UI_DOCUMENT = 'UI-Entwurf';
const MAX_NAME = 80;
const MAX_QUOTE = 120;

const clean = (value, length) => (typeof value === 'string' ? value : '').replace(/\s+/g, ' ').trim().slice(0, length);

/**
 * A note like the ones on marked passages (notes.js), for example
 * "Anmerkung zu UI-Entwurf Prototyp, Speichern, Fassung 0a1b2c3d:".
 */
export function noteOnComponent({ name, text }, page, commit) {
  const place = [`${UI_DOCUMENT} ${page}`, clean(name, MAX_NAME).replaceAll(':', ''), `Fassung ${commit.slice(0, 8)}`].filter(Boolean).join(', ');
  return { document: UI_DOCUMENT, place, start: 0, text: '', quote: clean(text, MAX_QUOTE) };
}

export function createUiDraft({ onNote, onWide }) {
  const $ = id => document.getElementById(id);
  const frame = $('ui-draft-frame');
  let ref = null;
  let draft = null;
  let page = null;        // the page on screen, one of draft.files
  let annotating = false;

  function setAnnotating(on) {
    annotating = on;
    $('ui-draft-note').setAttribute('aria-pressed', on);
    frame.contentWindow.postMessage({ annotate: on }, '*');  // the sandbox has no origin that could be named here
    renderHint();
  }

  function setWide(on) {
    $('ui-draft-wide').setAttribute('aria-pressed', on);
    $('ui-draft-wide').textContent = on ? 'Dialog wieder zeigen' : 'Breit ansehen';
    onWide(on);
  }

  function renderHint() {
    if (!page) return;
    const when = new Date(draft.date).toLocaleString('de-DE', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
    $('ui-draft-hint').textContent = annotating
      ? 'Klicke auf die Stelle, zu der du etwas sagen möchtest.'
      : `${draft.accepted ? 'Angenommene Fassung' : 'Entwurf des UI-Designers'} vom ${when}.${draft.outdated ? ' Ein neuerer Stand lässt sich gerade nicht aus Git holen.' : ''}`;
  }

  function show(file) {
    page = file;
    for (const button of $('ui-draft-pages').children) button.setAttribute('aria-pressed', button.dataset.name === file?.name);
    const address = file ? `/ui/${ref}/${draft.commit}/${file.name}` : 'about:blank';
    if (frame.dataset.address !== address) {  // a refresh must not reset what the RE has clicked in the draft
      frame.dataset.address = address;
      annotating = false;
      $('ui-draft-note').setAttribute('aria-pressed', false);
      frame.src = address;
    }
    renderHint();
  }

  function render(newRef, newDraft, takesNotes) {
    const keep = newRef === ref && page?.name;
    ref = newRef;
    draft = newDraft;
    const files = draft?.files ?? [];
    $('ui-draft-note').hidden = !takesNotes;
    $('ui-draft-pages').replaceChildren(...files.map(file => {
      const button = document.createElement('button');
      Object.assign(button, { type: 'button', textContent: file.title, onclick: () => show(file) });
      button.dataset.name = file.name;
      return button;
    }));
    show(files.find(file => file.name === keep) ?? files[0] ?? null);
  }

  $('ui-draft-note').addEventListener('click', () => setAnnotating(!annotating));
  $('ui-draft-wide').addEventListener('click', () => setWide($('ui-draft-wide').getAttribute('aria-pressed') !== 'true'));
  addEventListener('message', event => {
    if (event.source !== frame.contentWindow || !annotating || !page) return;
    setAnnotating(false);
    if (event.data?.component) onNote(noteOnComponent(event.data.component, page.title, draft.commit));
  });
  return { render, setWide };
}
