const CRLF = '\r\n';
const encoder = new TextEncoder();

// iCalendar TEXT values can't contain literal line breaks.
const escapeText = value => value
  .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, '')
  .replace(/\\/g, '\\\\')
  .replace(/\r\n|\r|\n/g, '\\n')
  .replace(/[,;]/g, '\\$&');

function fold(line) {
  let result = '', bytes = 0;
  for (const char of line) {
    const size = encoder.encode(char).length;
    if (bytes + size > 75) {
      result += CRLF + ' ';
      bytes = 1;
    }
    result += char;
    bytes += size;
  }
  return result;
}

export function serviceCalendar(record, vehicleName, now = new Date()) {
  const date = record.nextDate;
  if (typeof date !== 'string' || date.length !== 10 || !/^\d{4}-\d{2}-\d{2}$/.test(date) || date.startsWith('0000-')) return null;
  const check = new Date(date + 'T00:00:00Z');
  if (!Number.isFinite(check.getTime()) || check.toISOString().slice(0, 10) !== date) return null;
  const uid = `service-${encodeURIComponent(record.id)}@garagelog.local`;
  const stamp = now.toISOString().replace(/[-:]|\.\d{3}/g, '');
  return [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//GarageLog//Service Calendar//EN',
    'BEGIN:VEVENT', 'UID:' + uid, 'DTSTAMP:' + stamp,
    'DTSTART;VALUE=DATE:' + date.replaceAll('-', ''),
    'SUMMARY:' + escapeText(record.title + ' (' + vehicleName + ')'),
    'TRANSP:TRANSPARENT', 'END:VEVENT', 'END:VCALENDAR', '',
  ].map(fold).join(CRLF);
}
