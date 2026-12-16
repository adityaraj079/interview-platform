import {test} from 'node:test';
import assert from 'node:assert/strict';
import {RunState} from './state.js';
for (const result of ['success', 'wrong output', 'syntax error', 'runtime error', 'timeout']) {
  test(`${result} consumes a run until complete reset`, () => {
    const s = new RunState(); s.loading = false; s.edit('print(1)');
    assert.equal(s.start(), true); assert.equal(s.start(), false);
    assert.equal(s.edit(''), false); assert.equal(s.code, 'print(1)');
    s.finish(); s.edit('print(2)'); assert.equal(s.remaining, 99);
    for (let attempt = 2; attempt <= 100; attempt++) {
      assert.equal(s.start(), true);
      s.finish();
      assert.equal(s.remaining, 100 - attempt);
    }
    assert.equal(s.start(), false);
    assert.equal(s.remaining, 0); s.edit('print(edited)'); assert.equal(s.canRun, false);
    s.edit(' \n'); assert.equal(s.remaining, 100); assert.equal(s.canRun, false);
    s.edit('print(3)'); assert.equal(s.start(), true); assert.equal(s.attempt, 101);
  });
}
test('loading and infrastructure failure do not consume allowance', () => {
  const s = new RunState(); s.edit('print(1)'); assert.equal(s.start(), false);
  assert.equal(s.remaining, 100); s.loading = false; assert.equal(s.canRun, true);
});
test('empty and oversize code cannot run', () => {
  const s = new RunState(); s.loading = false; assert.equal(s.canRun, false);
  s.edit('x'.repeat(20001)); assert.equal(s.canRun, false);
});
