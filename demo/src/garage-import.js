export const IMPORT_LIMIT = 64 * 1024;

export function inspectGarageExport(contents) {
  let data;
  if (new TextEncoder().encode(contents).length > IMPORT_LIMIT)
    throw new Error('Choose a garage export smaller than 64 KiB.');
  try { data = JSON.parse(contents); }
  catch { throw new Error('Choose a valid GarageLog JSON export.'); }
  if (!data || data.format !== 1 || !Array.isArray(data.vehicles) || !data.vehicles.length ||
      data.vehicles.some(v => !v || typeof v.make !== 'string' || typeof v.model !== 'string' ||
        !Array.isArray(v.maintenance) || !Array.isArray(v.problems)))
    throw new Error('Choose a nonempty GarageLog version 1 export.');
  if (new TextEncoder().encode(JSON.stringify(data)).length > IMPORT_LIMIT)
    throw new Error('Choose a garage export smaller than 64 KiB.');
  return {
    data,
    vehicles: data.vehicles.map(v => [v.year, v.make, v.model].join(' ') +
      (typeof v.nickname === 'string' && v.nickname ? ' (' + v.nickname + ')' : '')),
    services: data.vehicles.reduce((n, v) => n + v.maintenance.length, 0),
    problems: data.vehicles.reduce((n, v) => n + v.problems.length, 0),
  };
}
