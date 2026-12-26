import assert from 'node:assert/strict';
import test from 'node:test';
import { sourceOf, suggestionOf } from '../scripts/klaerung/ui/chat.js';

test('links to the texts lead to a feature, its document and the entry', () => {
  assert.deepEqual(sourceOf('#12 PBI-12-01, AK-12-01-03', 'features/12/pbis/PBI-12-01-annehmen.md'),
    { ref: 12, file: 'PBI-12-01-annehmen.md', dialog: false, id: 'AK-12-01-03' });
  assert.deepEqual(sourceOf('#7 Konzept', './features/7/konzept.md'), { ref: 7, file: null, dialog: false, id: null });
  assert.equal(sourceOf('Modell', 'modelle/domain-model.md'), null);
  assert.equal(sourceOf('x', 'javascript:alert(1)'), null);
});

test('a suggestion becomes a note, unless something is missing', () => {
  const text = 'Feature: #12\nStelle: PBI-12-01, AK-12-01-03\nZitat: „binnen 14 Tagen“\nText: Bitte den Beginn nennen.\nSonst unklar.';
  assert.deepEqual(suggestionOf(text), { ref: 12, note: { document: 'PBI-12-01', place: 'PBI-12-01, AK-12-01-03', start: 0,
    text: 'binnen 14 Tagen', quote: 'binnen 14 Tagen', comment: 'Bitte den Beginn nennen.\nSonst unklar.' } });
  assert.equal(suggestionOf('Feature: 12\nStelle: Konzept'), null);
});
