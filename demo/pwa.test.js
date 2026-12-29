import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import test from 'node:test';

const read = path => readFileSync(new URL(path, import.meta.url));

test('home-screen metadata launches GarageLog and references bundled icons', () => {
  const html = read('./index.html').toString();
  assert.match(html, /rel="manifest" href="\/manifest\.webmanifest"/);
  assert.match(html, /rel="apple-touch-icon" sizes="180x180" href="\/garage-icon-180\.png"/);
  assert.match(html, /rel="icon" type="image\/svg\+xml" href="\/garage-icon\.svg"/);
  const manifest = JSON.parse(read('./public/manifest.webmanifest'));
  assert.equal(manifest.name, 'GarageLog');
  assert.equal(manifest.start_url, '/');
  assert.equal(manifest.scope, '/');
  assert.equal(manifest.display, 'standalone');
  assert.deepEqual(manifest.icons.map(icon => icon.sizes), ['192x192', '512x512']);
  for (const icon of [...manifest.icons, {src:'/garage-icon-180.png', sizes:'180x180', type:'image/png'}]) {
    assert.equal(icon.type, 'image/png');
    const png = read('./public' + icon.src);
    assert.equal(png.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
    assert.equal(png.subarray(12, 16).toString(), 'IHDR');
    assert.equal(png.readUInt32BE(16) + 'x' + png.readUInt32BE(20), icon.sizes);
  }
});
