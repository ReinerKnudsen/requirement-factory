import assert from 'node:assert/strict';
import test from 'node:test';
import { composeNotes, findPassage } from '../scripts/klaerung/ui/notes.js';
import { criterionId } from '../scripts/klaerung/ui/text.js';

test('a note names place and quotation before the comment', () => {
  const note = { place: 'PBI-3-01, AK-3-01-02 Frist', quote: 'F1.1: 14 Tage', comment: ' Ab wann?\n' };
  assert.equal(composeNotes([note]), 'Anmerkung zu PBI-3-01, AK-3-01-02 Frist:\n> „F1.1: 14 Tage“\n\nAb wann?');
  assert.equal(composeNotes([]), '');
  assert.ok(composeNotes([{ ...note, quote: 'x'.repeat(900) }]).length < 400);
});

test('a passage is found again near its old position', () => {
  const text = 'Frist. Neu eingefügt. Frist. Ende';
  assert.equal(findPassage(text, { text: 'Frist', start: 20 }), 22);
  assert.equal(findPassage(text, { text: 'Frist', start: 1 }), 0);
  assert.equal(findPassage(text, { text: 'fehlt', start: 1 }), -1);
});

test('a criterion in a list is known by the id at its end', () => {
  assert.equal(criterionId('•Artikel benötigen eine eindeutige Nummer. (AK-3-01-02)'), 'AK-3-01-02');
  assert.equal(criterionId('Prüfung zu (AK-3-01-02) steht aus'), null);
});
