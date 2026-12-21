import {test} from 'node:test';
import assert from 'node:assert/strict';
import {garageExport} from './src/garage-export.js';

test('garage exports are dated and distinguish browser preview from account', () => {
  const now = new Date('2026-12-21T23:59:00.000Z');
  const vehicles = [{
    id: 'test', nickname: 'Test vehicle', mileage: 123,
    maintenance: [{title: 'Oil & filter'}],
    problems: [{title: 'Noise', hypotheses: 'Inspect fasteners'}],
  }];
  const preview = garageExport(vehicles, true, now);
  const account = garageExport(vehicles, false, now);
  assert.equal(preview.filename, 'garagelog-preview-2026-12-21.json');
  assert.equal(account.filename, 'garagelog-account-2026-12-21.json');
  assert.equal(account.contents, preview.contents);
  assert.deepEqual(JSON.parse(account.contents), {
    format: 1, exportedAt: now.toISOString(), vehicles,
  });
});
