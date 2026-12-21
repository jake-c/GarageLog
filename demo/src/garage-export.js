export function garageExport(vehicles, isPreview, now = new Date()) {
  const exportedAt = now.toISOString();
  const source = isPreview ? 'preview' : 'account';
  return {
    filename: `garagelog-${source}-${exportedAt.slice(0, 10)}.json`,
    contents: JSON.stringify({format: 1, exportedAt, vehicles}, null, 2),
  };
}
