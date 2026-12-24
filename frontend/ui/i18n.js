// Interface language. Pages are written in Chinese; in English mode this module rewrites rendered text and a few
// attributes from the dictionary in lib/i18n-en.js, including everything pages render later (MutationObserver).
// A text is only replaced when every Chinese fragment in it is known, so question content, word meanings and the
// learner's own notes stay as they are. The choice is stored per browser and applied by reloading the page.
import en from '../lib/i18n-en.js';

const KEY = 'ielts-lang';
const HAN = /[一-鿿]/;
const ATTRS = ['title', 'aria-label', 'placeholder', 'alt'];
const SKIP = 'script,style,[contenteditable="true"],[data-i18n-skip]';
const SKIP_TEXT = SKIP + ',textarea'; // a textarea's text is the learner's own; its placeholder is still interface

export const lang = (() => { try { return localStorage.getItem(KEY) === 'en' ? 'en' : 'zh'; } catch { return 'zh'; } })();
export const locale = lang === 'en' ? 'en-GB' : 'zh-CN';

const keys = Object.keys(en).sort((a, b) => b.length - a.length);
const fragments = new RegExp(keys.map(k => k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'g');
const PUNCT = { '，': ', ', '。': '. ', '：': ': ', '；': '; ', '、': ', ', '？': '? ', '！': '! ', '（': ' (', '）': ') ', '“': '“', '”': '”', '「': '“', '」': '”' };

// Translate one piece of interface text; returns it unchanged in Chinese mode or when part of it is unknown.
export function t(text) {
  if (lang !== 'en' || typeof text !== 'string' || !HAN.test(text)) return text;
  const lead = text.match(/^\s*/)[0], trail = text.match(/\s*$/)[0], core = text.trim();
  if (Object.hasOwn(en, core)) return lead + en[core] + trail;
  let out = core.replace(fragments, m => ` ${en[m]} `);
  if (HAN.test(out)) return text;
  out = out.replace(/[，。：；、？！（）“”「」]/g, c => PUNCT[c])
    .replace(/\s+/g, ' ').replace(/\s+([,.;:!?)])/g, '$1').replace(/\(\s+/g, '(').replace(/([,;:]){2,}/g, '$1').trim();
  return lead + out + trail;
}

function translateElement(el) {
  for (const name of ATTRS) {
    const value = el.getAttribute(name);
    if (value && HAN.test(value)) { const next = t(value); if (next !== value) el.setAttribute(name, next); }
  }
}

function translateTree(node) {
  if (node.nodeType === Node.TEXT_NODE) {
    if (HAN.test(node.data) && !node.parentElement?.closest(SKIP_TEXT)) { const next = t(node.data); if (next !== node.data) node.data = next; }
    return;
  }
  if (node.nodeType !== Node.ELEMENT_NODE || node.closest(SKIP)) return;
  translateElement(node);
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
    acceptNode: n => n.nodeType === Node.ELEMENT_NODE && n.matches(SKIP) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT
  });
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    if (n.nodeType === Node.TEXT_NODE) { if (HAN.test(n.data) && n.parentElement.tagName !== 'TEXTAREA') { const next = t(n.data); if (next !== n.data) n.data = next; } }
    else translateElement(n);
  }
}

// The button shows the language it switches to, in that language, so it is never translated itself.
export function langToggle(className) {
  const label = lang === 'en' ? '中文' : 'English';
  return `<button type="button" class="${className}" data-lang-toggle data-i18n-skip lang="${lang === 'en' ? 'zh-CN' : 'en'}" aria-label="${lang === 'en' ? '切换到中文' : 'Switch to English'}">${className === 'lang-switch' ? '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.6 5.7 3.6 9s-1.1 6.3-3.6 9c-2.5-2.7-3.6-5.7-3.6-9S9.5 5.7 12 3z"/></svg>' : ''}<span>${label}</span></button>`;
}

// Practice and listening pages use a compact header without the sidebar; give it a toggle next to the theme one.
function mountHeaderToggle() {
  for (const header of document.querySelectorAll('.practice-header')) {
    if (!header.querySelector('[data-lang-toggle]')) header.insertAdjacentHTML('beforeend', langToggle('lang-toggle'));
  }
}

// Node unit tests import modules that import this one; only touch the page in a browser.
const browser = typeof document !== 'undefined';

if (browser) document.addEventListener('click', event => {
  if (!event.target.closest('[data-lang-toggle]')) return;
  try { localStorage.setItem(KEY, lang === 'en' ? 'zh' : 'en'); } catch { return; }
  location.reload();
});

if (browser && lang === 'en') {
  document.documentElement.lang = 'en';
  translateTree(document.documentElement);
  new MutationObserver(records => {
    for (const r of records) {
      if (r.type === 'childList') r.addedNodes.forEach(translateTree);
      else if (r.type === 'characterData') translateTree(r.target);
      else if (!r.target.closest(SKIP)) translateElement(r.target);
    }
  }).observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
}
const startHeader = () => { mountHeaderToggle(); new MutationObserver(mountHeaderToggle).observe(document.body, { childList: true, subtree: true }); };
if (browser) { if (document.body) startHeader(); else document.addEventListener('DOMContentLoaded', startHeader); }
