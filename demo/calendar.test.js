import assert from 'node:assert/strict';
import test from 'node:test';
import { serviceCalendar } from './src/calendar.js';

const now = new Date('2026-12-08T20:00:00.000Z');
const record = {id:'service-1', title:'Oil change', nextDate:'2027-03-14', notes:'private test note'};

test('exports an all-day event for the recorded date without notes or alarms', () => {
  const calendar = serviceCalendar(record, 'Test truck', now);
  assert.equal(calendar, [
    'BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//GarageLog//Service Calendar//EN',
    'BEGIN:VEVENT','UID:service-service-1@garagelog.local','DTSTAMP:20261208T200000Z',
    'DTSTART;VALUE=DATE:20270314','SUMMARY:Oil change (Test truck)',
    'TRANSP:TRANSPARENT','END:VEVENT','END:VCALENDAR','',
  ].join('\r\n'));
  assert.equal(calendar.includes(record.notes), false);
});

test('skips missing or impossible dates and allows leap days', () => {
  for (const nextDate of ['', undefined, '2027-02-29', '0000-01-01', '2027-01-01\n', '2027-3-4']) {
    assert.equal(serviceCalendar({...record, nextDate}, 'Test truck', now), null);
  }
  assert.match(serviceCalendar({...record, nextDate:'2028-02-29'}, 'Test truck', now), /DTSTART;VALUE=DATE:20280229/);
});

test('escapes calendar text and folds multibyte input without splitting characters', () => {
  const intro = 'Oil, tires; \\ check\r\nSUMMARY:';
  const calendar = serviceCalendar({...record,title:intro+'🚗'.repeat(40)}, 'Truck', now);
  for (const line of calendar.split('\r\n')) assert.ok(Buffer.byteLength(line) <= 75);
  assert.ok(calendar.includes('\r\n '));
  const line = calendar.replaceAll('\r\n ', '').split('\r\n').find(v => v.startsWith('SUMMARY:'));
  assert.equal(line, 'SUMMARY:Oil\\, tires\\; \\\\ check\\nSUMMARY:' + '🚗'.repeat(40) + ' (Truck)');
});
