// The answer field holds plain text in which every answer starts with its id:
//
//   F1.1: Am Namen.
//   AN-03: bestätigt
//
// These functions only turn text into text, so they can be tested without a browser.

const PREFIX = /^(F\d+\.\d+|AN-\d+(?:-\d+)?):[ \t]?/;
const UNFINISHED = /^(abgelehnt, weil|geändert:)$/;

export const DECISIONS = [
  { label: 'Bestätigen', value: 'bestätigt' },
  { label: 'Ablehnen', value: 'abgelehnt, weil ' },
  { label: 'Ändern', value: 'geändert: ' },
];

/** Every open question with its open assumptions, then the assumptions without an open question. */
function openGroups(dialog) {
  const open = new Set(dialog.assumptions.filter(a => a.status === 'offen').map(a => a.id));
  const groups = dialog.questions.filter(q => q.open)
    .map(({ id, assumptions }) => ({ id, assumptions: assumptions.filter(a => open.delete(a)) }));
  return { groups, rest: [...open] };
}

/** Open ids in reading order; an assumption follows the question that introduced it. */
export function openIds(dialog) {
  const { groups, rest } = openGroups(dialog);
  return [...groups.flatMap(({ id, assumptions }) => [id, ...assumptions]), ...rest];
}

/**
 * Split into parts {id, value, start, end}; text before the first id has the id null.
 * "F4.1: AN-65: bestätigt" in one line are two parts: the empty question and its assumption.
 */
export function parse(text) {
  const parts = [];
  let position = 0;
  for (let line of text.split('\n')) {
    let match = line.match(PREFIX);
    if (match && isQuestion(match[1]) && PREFIX.test(line.slice(match[0].length))) {
      const start = position;
      position += match[0].length;
      parts.push({ id: match[1], value: '', start, valueStart: position, end: position });
      line = line.slice(match[0].length);
      match = line.match(PREFIX);
    }
    if (match) {
      parts.push({ id: match[1], value: line.slice(match[0].length), start: position, valueStart: position + match[0].length });
    } else if (parts.length) {
      parts.at(-1).value += '\n' + line;
    } else {
      parts.push({ id: null, value: line, start: position, valueStart: position });
    }
    position += line.length + 1;
    parts.at(-1).end = position - 1;
  }
  return parts;
}

const isQuestion = id => id?.startsWith('F');
const format = parts => parts.map((part, index) => {
  const gap = index === 0 ? '' : isQuestion(part.id) ? '\n\n' : '\n';
  return gap + (part.id ? `${part.id}: ` : '') + part.value;
}).join('');

/** Offer every open id once. Whatever the person has written stays, also under ids that are no longer open. */
export function prepare(text, ids) {
  const written = parse(text).map(part => ({ ...part, value: part.value.trim() }));
  const value = id => written.filter(part => part.id === id).map(part => part.value).filter(Boolean).join('\n');
  const free = value(null);
  const rest = written.filter(part => part.id && part.value && !ids.includes(part.id));
  return format([...(free ? [{ id: null, value: free }] : []), ...ids.map(id => ({ id, value: value(id) })), ...rest]);
}

export function setValue(text, id, value) {
  const part = parse(text).find(p => p.id === id);
  if (!part) {
    const start = text.trim() ? text.trimEnd() + '\n' : '';
    return start + `${id}: ${value}`;
  }
  const following = part.value.match(/\n*$/)[0];
  return text.slice(0, part.valueStart).replace(/:$/, ': ') + value + following + text.slice(part.end);
}

export const idAt = (text, position) => parse(text).findLast(part => part.start <= position)?.id ?? null;

export function endOf(text, id) {
  const part = parse(text).find(p => p.id === id);
  return part ? part.valueStart + part.value.replace(/\n+$/, '').length : text.length;
}

/**
 * Ids that already have an answer, and ids where a reason is still missing.
 * Whoever decides all assumptions of a question has answered the question too.
 */
export function progress(text, dialog) {
  const answered = new Set(), unfinished = new Set();
  for (const { id, value } of parse(text)) {
    if (!id || !value.trim()) continue;
    (UNFINISHED.test(value.trim()) ? unfinished : answered).add(id);
  }
  for (const { id, assumptions } of openGroups(dialog).groups) {
    if (assumptions.length && assumptions.every(a => answered.has(a))) answered.add(id);
  }
  return { answered, unfinished };
}

/** The comment to post: no empty ids, assumptions as a list under their question. */
export function compose(text) {
  const parts = parse(text).map(part => ({ ...part, value: part.value.trim() }));
  const blocks = [];
  for (const part of parts) {
    if (!part.id || isQuestion(part.id) || !blocks.length) blocks.push([part]);
    else blocks.at(-1).push(part);
  }
  return blocks
    .filter(block => block.some(part => part.value))
    .map(block => block.filter((part, index) => part.value || index === 0 && isQuestion(part.id)).map(part =>
      isQuestion(part.id) ? `${part.id}: ${part.value}`.trimEnd()
        : part.id ? `- ${part.id}: ${part.value.replaceAll('\n', '\n  ')}` : part.value).join('\n'))
    .join('\n\n');
}
