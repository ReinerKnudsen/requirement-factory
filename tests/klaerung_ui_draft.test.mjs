import assert from 'node:assert/strict';
import test from 'node:test';
import { composeNotes } from '../scripts/klaerung/ui/notes.js';
import { uiDecision } from '../scripts/klaerung/ui/open.js';
import { stepOf } from '../scripts/klaerung/ui/phases.js';
import { noteOnComponent } from '../scripts/klaerung/ui/ui-draft.js';

const COMMIT = '0a1b2c3d'.repeat(5);

test('a click on a component becomes a note with page, component and version', () => {
  const note = noteOnComponent({ name: 'Speichern', text: '  Retoure\n speichern ' }, 'Prototyp', COMMIT);
  assert.equal(composeNotes([{ ...note, comment: 'Bitte nach unten.' }]),
    'Anmerkung zu UI-Entwurf Prototyp, Speichern, Fassung 0a1b2c3d:\n> „Retoure speichern“\n\nBitte nach unten.');
});

test('whatever a page sends stays short text in one line', () => {
  const note = noteOnComponent({ name: 'x:\nF1.1: ja'.repeat(50), text: { html: '<b>' } }, 'Prototyp', COMMIT);
  assert.ok(note.place.length < 130 && !/[\n:]/.test(note.place));
  assert.equal(note.quote, '');
});

test('the same label is called after what it accepts', () => {
  const inUi = { phase: 'RE-UI-Design', next_phase: 'RE-Ausarbeitung-bestaetigt' };
  assert.equal(stepOf(inUi, { files: [{}], prototype: false }).action, 'Ablauf bestätigen');
  assert.equal(stepOf(inUi, { files: [{}], prototype: true }).action, 'UI-Entwurf annehmen');
  assert.equal(stepOf(inUi, { files: [] }), undefined);
  assert.equal(stepOf({ ...inUi, phase: 'RE-Design' }, null).action, 'Ausarbeitung annehmen');
});

test('the decision of the Requirements Designer is found in the overview', () => {
  assert.equal(uiDecision('## UI\n\n**UI:** nötig für PBI-2-01, weil dort Eingaben nötig sind.\n\n## Offen'),
    'UI: nötig für PBI-2-01, weil dort Eingaben nötig sind.');
  assert.equal(uiDecision('Kein UI: nötig'), '');
  assert.equal(uiDecision(undefined), '');
});
