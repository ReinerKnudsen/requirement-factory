import assert from 'node:assert/strict';
import test from 'node:test';
import { compose, endOf, idAt, openIds, prepare, progress, setValue } from '../scripts/klaerung/ui/answer.js';

const dialog = {
  questions: [{ id: 'F1.1', open: true, assumptions: ['AN-01', 'AN-02'] }, { id: 'F1.2', open: false, assumptions: ['AN-03'] },
    { id: 'F1.3', open: true, assumptions: [] }],
  assumptions: [{ id: 'AN-01', status: 'offen' }, { id: 'AN-02', status: 'bestätigt' }, { id: 'AN-03', status: 'offen' }],
};

test('every open id is offered, assumptions below their question', () => {
  assert.deepEqual(openIds(dialog), ['F1.1', 'AN-01', 'F1.3', 'AN-03']);
  assert.equal(prepare('', ['F1.1', 'AN-01', 'F1.3']), 'F1.1: \nAN-01: \n\nF1.3: ');
});

test('preparing again keeps everything the person wrote', () => {
  const text = 'Vorab ein Hinweis.\n\nF1.1: ja,\naber später\nAN-09: bestätigt';
  const prepared = prepare(text, ['F1.1', 'F2.1']);
  assert.equal(prepared, 'Vorab ein Hinweis.\n\nF1.1: ja,\naber später\n\nF2.1: \nAN-09: bestätigt');
  assert.equal(prepare(prepared, ['F1.1', 'F2.1']), prepared);
});

test('a decision fills its own line and the caret lands behind it', () => {
  const text = setValue('F1.1: \nAN-01: \n\nF1.3: ', 'AN-01', 'geändert: ');
  assert.equal(text, 'F1.1: \nAN-01: geändert: \n\nF1.3: ');
  const caret = endOf(text, 'AN-01');
  assert.equal(text.slice(0, caret), 'F1.1: \nAN-01: geändert: ');
  assert.equal(idAt(text, caret), 'AN-01');
  assert.equal(setValue('', 'AN-04', 'bestätigt'), 'AN-04: bestätigt');
});

test('a rejection without a reason is not an answer yet', () => {
  const { answered, unfinished } = progress('F1.1: \nAN-01: abgelehnt, weil \nAN-02: bestätigt', dialog);
  assert.deepEqual([[...answered], [...unfinished]], [['AN-02'], ['AN-01']]);
});

test('deciding all assumptions of a question answers the question', () => {
  const two = { questions: [{ id: 'F1.1', open: true, assumptions: ['AN-01', 'AN-02'] }, { id: 'F1.2', open: true, assumptions: [] }],
    assumptions: [{ id: 'AN-01', status: 'offen' }, { id: 'AN-02', status: 'offen' }] };
  const answered = text => [...progress(text, two).answered].sort();
  assert.deepEqual(answered('F1.1: \nAN-01: bestätigt\nAN-02: '), ['AN-01']);
  assert.deepEqual(answered('F1.1: \nAN-01: bestätigt\nAN-02: geändert: je Jahr\n\nF1.2: '), ['AN-01', 'AN-02', 'F1.1']);
  assert.deepEqual(answered('F1.1: Nur im Inland.\nAN-01: '), ['F1.1']);
});

test('question and assumption may share a line', () => {
  const text = 'F1.1: AN-01: bestätigt\n\nF1.3: ja';
  assert.deepEqual([...progress(text, dialog).answered], ['AN-01', 'F1.3', 'F1.1']);
  assert.equal(compose(text), 'F1.1:\n- AN-01: bestätigt\n\nF1.3: ja');
  assert.equal(prepare(text, ['F1.1', 'AN-01', 'F1.3']), 'F1.1: \nAN-01: bestätigt\n\nF1.3: ja');
  assert.equal(setValue(text, 'AN-01', 'geändert: '), 'F1.1: AN-01: geändert: \n\nF1.3: ja');
  assert.equal(idAt(text, 3), 'F1.1');
  assert.equal(idAt(text, 12), 'AN-01');
});

test('the comment leaves out empty ids but keeps the question of a decided assumption', () => {
  assert.equal(compose('F1.1: \nAN-01: bestätigt\nAN-02: \n\nF1.2: \n\nF1.3: ja\nund nein'),
    'F1.1:\n- AN-01: bestätigt\n\nF1.3: ja\nund nein');
  assert.equal(compose('F1.1: \nAN-01: '), '');
});

test('assumptions numbered per feature are answered like the older ones', () => {
  const text = setValue('F1.1: \nAN-12-01: ', 'AN-12-01', 'geändert: ');
  assert.equal(text, 'F1.1: \nAN-12-01: geändert: ');
  assert.equal(idAt(text, text.length), 'AN-12-01');
});
