import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import en from '../frontend/lib/i18n-en.js';

const HAN = /[一-鿿]/;

test('every dictionary key is Chinese interface text and every value is free of Chinese', () => {
  for (const [zh, english] of Object.entries(en)) {
    assert.match(zh, HAN, `key without Chinese: ${zh}`);
    assert.doesNotMatch(english, HAN, `untranslated value for ${zh}`);
  }
});

test('the dictionary source has no duplicate keys (a later one would silently win)', async () => {
  const source = await readFile(new URL('../frontend/lib/i18n-en.js', import.meta.url), 'utf8');
  const keys = [...source.matchAll(/^\s*'((?:[^'\\]|\\.)*)':/gm)].map(m => m[1]);
  const seen = new Set(), dupes = keys.filter(k => seen.has(k) || !seen.add(k));
  assert.deepEqual(dupes, []);
});

test('every page loads the language module before its own scripts', async () => {
  for (const page of ['index', 'practice', 'mock', 'words', 'review', 'listening-clips', 'import-preview']) {
    const html = await readFile(new URL(`../frontend/${page}.html`, import.meta.url), 'utf8');
    const i18n = html.indexOf('src="ui/i18n.js"');
    assert.ok(i18n > 0, `${page}.html does not load ui/i18n.js`);
    assert.ok([...html.matchAll(/<script type="module" src="([^"]+)"/g)][0][1] === 'ui/i18n.js', `${page}.html loads another module first`);
  }
});
