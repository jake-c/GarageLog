import test from 'node:test';
import assert from 'node:assert/strict';
import { garageExport } from './src/garage-export.js';
import { inspectGarageExport, IMPORT_LIMIT } from './src/garage-import.js';

const vehicle = {year: 2010, make:'Test', model:'Car', maintenance:[{title:'Oil'}], problems:[{title:'Noise'}]};
test('preview shows vehicle names and counts without altering the data', () => {
  const {contents}=garageExport([vehicle],true);
  const staged=inspectGarageExport(contents);
  assert.deepEqual(staged.vehicles,['2010 Test Car']);
  assert.equal(staged.services,1);
  assert.equal(staged.problems,1);
  assert.deepEqual(staged.data,JSON.parse(contents));
});
test('malformed, empty, and wrong-version files cannot be staged', () => {
  for(const contents of ['{', 'null', '{"format":2,"vehicles":[]}', '{"format":1,"vehicles":[]}', '{"format":1,"vehicles":[null]}', '{"format":1,"vehicles":[{"make":"A","model":"B"}]}'])
    assert.throws(()=>inspectGarageExport(contents), /GarageLog/);
});
test('limit uses bytes, including multibyte characters and padded files', () => {
  const contents=JSON.stringify({format:1, vehicles:[{...vehicle, notes:'é'.repeat(IMPORT_LIMIT/2)}]});
  assert.ok(contents.length<IMPORT_LIMIT);
  assert.throws(()=>inspectGarageExport(contents), /64 KiB/);
  assert.throws(()=>inspectGarageExport(' '.repeat(IMPORT_LIMIT+1)), /64 KiB/);
});
