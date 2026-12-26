// Notes the RE attaches to a marked passage of the concept or a PBI.
//
// A note is {document, place, start, text, quote, comment}. `start` and `text` find the passage
// again in the document's plain text; `place` and `quote` tell the reader where it is.

const MAX_QUOTE = 300;
const ENTRY = /^(AK|TF|DEP|AN)-\d[\d-]*/;
const LABELLED = /^AK-\d/;
const CRITERION = /\((AK-\d[\d-]*)\)\s*$/;

/** One comment section per note. The quotation mark keeps a quoted "F1.1: ..." from counting as an answer. */
export function composeNotes(notes) {
  return notes.map(({ place, quote, comment }) => {
    const short = quote.length > MAX_QUOTE ? `${quote.slice(0, MAX_QUOTE).trimEnd()} …` : quote;
    return `Anmerkung zu ${place}:\n${short ? `> „${short}“\n` : ''}\n${comment.trim()}`;
  }).join('\n\n');
}

/** Offset of `text` in `whole`; if it occurs several times, the one closest to where it was marked. */
export function findPassage(whole, { text, start }) {
  let best = -1;
  if (!text) return best;
  for (let at = whole.indexOf(text); at >= 0; at = whole.indexOf(text, at + 1)) {
    if (best < 0 || Math.abs(at - start) < Math.abs(best - start)) best = at;
  }
  return best;
}

const elementOf = node => (node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement);

/** "AK-3-01-02" of a criterion written as list item "Text. (AK-3-01-02)", otherwise null. */
export const criterionId = text => text.match(CRITERION)?.[1] ?? null;

const isPlace = node => {
  if (node.tagName === 'STRONG') return LABELLED.test(node.textContent);
  return !node.matches('.item') || criterionId(node.textContent) !== null;
};

/** "PBI-3-01, AK-3-01-02 Frist": the document and the closest entry or heading above the passage. */
function placeOf(root, range) {
  const at = elementOf(range.startContainer);
  const entry = at.closest('tr, .assumptions li')?.firstElementChild.textContent.match(ENTRY)?.[0];
  const above = [...root.querySelectorAll('h2, h3, strong, .item:not(.nested)')].filter(node => isPlace(node)
    && (node.contains(at) || node.compareDocumentPosition(at) & Node.DOCUMENT_POSITION_FOLLOWING));
  const nearest = above.at(-1)?.textContent.trim();
  const label = entry ?? (nearest && (criterionId(nearest) ?? nearest));
  return [root.dataset.document, label].filter(Boolean).join(', ');
}

/** The marked passage as a note without a comment, or null if nothing usable is marked. */
export function noteFromSelection(selection) {
  if (!selection.rangeCount || selection.isCollapsed) return null;
  const range = selection.getRangeAt(0);
  const root = elementOf(range.startContainer).closest('[data-document]');
  if (!root?.contains(range.endContainer)) return null;  // one note belongs to one document
  const quote = selection.toString().replace(/\s+/g, ' ').trim();
  if (!quote) return null;
  const before = document.createRange();
  before.setStart(root, 0);
  before.setEnd(range.startContainer, range.startOffset);
  return { document: root.dataset.document, place: placeOf(root, range), start: before.toString().length, text: range.toString(), quote };
}

/** Where the note's passage is now, or null if the document changed there. */
export function rangeOf(note) {
  const root = [...document.querySelectorAll('[data-document]')].find(node => node.dataset.document === note.document);
  const start = root ? findPassage(root.textContent, note) : -1;
  if (start < 0) return null;
  const range = document.createRange();
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const end = start + note.text.length;
  let position = 0;
  while (walker.nextNode()) {
    const { length } = walker.currentNode.data;
    if (position <= start && start < position + length) range.setStart(walker.currentNode, start - position);
    if (position < end && end <= position + length) {
      range.setEnd(walker.currentNode, end - position);
      break;
    }
    position += length;
  }
  return range;
}

export function highlight(notes) {
  if (!globalThis.CSS?.highlights) return;  // older browsers: the list of notes still works
  CSS.highlights.set('note', new Highlight(...notes.map(rangeOf).filter(Boolean)));
}
