import assert from 'node:assert/strict';
import test from 'node:test';
import { openPoints, splitReport } from '../scripts/klaerung/ui/open.js';

test('open points are sorted by who takes care of them', () => {
  const readme = `## Offene Fragen früher
- alt

## Offen

- RE: Woran wird die Frist geprüft?
  Es gibt noch keine Liste.
- **Factory:** DEP-12 bei #7 eintragen.
- Noch ohne Zuordnung.

## Danach
- RE: gehört nicht dazu`;
  assert.deepEqual(openPoints(readme), {
    re: ['Woran wird die Frist geprüft?\n  Es gibt noch keine Liste.'],
    factory: ['DEP-12 bei #7 eintragen.'],
    other: ['Noch ohne Zuordnung.'],
  });
  assert.deepEqual(openPoints('## Offen\n- RE: Letzter Abschnitt').re, ['Letzter Abschnitt']);
  assert.deepEqual(openPoints(undefined), { re: [], factory: [], other: [] });
});

test('a report ends for the RE where the part for the assistants begins', () => {
  assert.deepEqual(splitReport('Fertig.\n\n**Für die Assistenten:**\nI1.1: erledigt'), ['Fertig.', 'I1.1: erledigt']);
  assert.deepEqual(splitReport('Für die Assistenten gibt es nichts.'), ['Für die Assistenten gibt es nichts.', '']);
});
