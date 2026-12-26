// Shows source text as DOM nodes. Never uses innerHTML: the text comes from other people.

const INLINE = /\[([^\]\n]+)\]\(([^\s)]+)\)|(https?:\/\/[^\s<>)"]+[^\s<>)".,;:])|\*\*(.+?)\*\*|`([^`\n]+)`|\bAN[- ]?(\d{1,4}(?:-\d{1,3})?)\b|\b(F\d+\.\d+)\b/g;
const DEFINITION = /^[ \t>*_-]*(?:[a-z]\) )?\**AN[- ]?(\d{1,4}(?:-\d{1,3})?)\b\**[ \t]*(?:\([^)\n]*\))?\**[ \t]*:/;
const DRAFT_HEADING = /^[A-ZÄÖÜ][A-ZÄÖÜ ,/-]{2,}(\s*\(.*\))?$/;

/** "3" (older numbering) becomes AN-03, "12-3" (third assumption of feature 12) becomes AN-12-03. */
export function assumptionId(number) {
  const parts = number.split('-').map(part => String(Number(part)));
  return ['AN', ...parts.slice(0, -1), parts.at(-1).padStart(2, '0')].join('-');
}

export function el(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children.filter(child => child !== null && child !== undefined));
  return node;
}

function link(label, href) {
  return el('a', { href, target: '_blank', rel: 'noopener noreferrer', textContent: label });
}

/** `idNode(id, text)` creates the node for AN and F ids, `fileNode(label, path)` for links to other files. */
function inline(text, make) {
  const nodes = [];
  let position = 0;
  for (const match of text.matchAll(INLINE)) {
    nodes.push(text.slice(position, match.index));
    const [all, label, href, url, bold, code, assumption, question] = match;
    if (href) nodes.push(/^https?:\/\//.test(href) ? link(label, href) : make.fileNode(label, href));
    else if (url) nodes.push(link(url, url));
    else if (bold) nodes.push(el('strong', {}, ...inline(bold, make)));
    else if (code) nodes.push(el('code', { textContent: code }));
    else nodes.push(make.idNode(assumption ? assumptionId(assumption) : question, all));
    position = match.index + all.length;
  }
  return [...nodes, text.slice(position)];
}

function table(lines, make) {
  const cells = line => line.trim().replace(/^\||\|$/g, '').split('|').map(cell => cell.trim());
  const [head, , ...rows] = lines;
  const row = (line, tag) => el('tr', {}, ...cells(line).map(cell => el(tag, {}, ...inline(cell, make))));
  return el('div', { className: 'table' }, el('table', {},
    el('thead', {}, row(head, 'th')), el('tbody', {}, ...rows.map(line => row(line, 'td')))));
}

/**
 * `block(language, text)` may return a node for a fenced block.
 * `after(id)` may return a node to place below the line that defines an assumption.
 */
export function richText(text, { idNode, fileNode = label => label, after = () => null, block = () => null, draft = false }) {
  const make = { idNode, fileNode };
  const result = document.createDocumentFragment();
  const lines = text.replace(/<!--[\s\S]*?-->/g, '').trim().split('\n');
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index];
    if (/^\s*```/.test(line)) {
      const start = index + 1;
      const language = line.trim().slice(3).trim();
      do index++; while (index < lines.length && !/^\s*```/.test(lines[index]));
      const content = lines.slice(start, index).join('\n');
      result.append(block(language, content) ?? el('pre', { textContent: content }));
      continue;
    }
    if (/^\s*\|/.test(line) && /^\s*\|[\s:|-]+$/.test(lines[index + 1] ?? '')) {
      let end = index;
      while (/^\s*\|/.test(lines[end] ?? '')) end++;
      result.append(table(lines.slice(index, end), make));
      index = end - 1;
      continue;
    }
    if (!line.trim()) {
      result.append(el('div', { className: 'gap' }));
      continue;
    }
    const heading = line.match(/^#{1,6} (.*)/)?.[1] ?? (draft && DRAFT_HEADING.test(line) ? line : null);
    const item = line.match(/^(\s*)([-*]|\d+[.)])\s+(.*)/);
    if (heading) result.append(el('h3', {}, ...inline(heading, make)));
    else if (item) {
      const node = el('div', { className: item[1] ? 'item nested' : 'item' },
        el('span', { className: 'bullet', textContent: /\d/.test(item[2]) ? item[2] : '•' }),
        el('div', {}, ...inline(item[3], make)));
      result.append(node);
    } else result.append(el('div', {}, ...inline(line, make)));
    const defined = line.match(DEFINITION);
    const extra = defined && after(assumptionId(defined[1]));
    if (extra) result.append(extra);
  }
  return result;
}
