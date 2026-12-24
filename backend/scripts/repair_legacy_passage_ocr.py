"""Correct misread words in Cambridge 4-8 article text against the page image.

The PDFs' embedded text layer is itself OCR. Each doubtful word is compared with
an independent Tesseract reading at the same position and replaced only when
that reading is confident and is a known word. Run after
import_legacy_source_papers.py. Report only, unless --apply is given.
"""
from __future__ import annotations

import argparse
import csv
import difflib
import io
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

import fitz

from import_legacy_source_papers import ROOT, write
from ocr_extractor import compute_sha256, get_tesseract_cmd

EDGE = '"\'“”‘’().,;:?!-–—'
# Readings that remain uncertain, or are real words; leave for manual review.
SKIP = {'thtt', 'sensu', 'foiled', 'Earth·', 'phenomenon,·', 'J6seph', 'S!,Jpplies', "f'ngeles"}
CACHE = ROOT / '.cache/legacy-passage-ocr'


def core(value):
    return value.strip(EDGE)


def vocabulary():
    counts = Counter()
    for path in (ROOT / 'resources/cambridge').glob('c*/test-*/reading.json'):
        for passage in json.loads(path.read_text(encoding='utf-8'))['passages']:
            for word in {core(w).lower() for b in passage['blocks'] for w in b['text'].split()}:
                counts[word] += 1
    # A misreading rarely recurs in several unrelated articles.
    return {word for word, count in counts.items() if count >= 2 and re.fullmatch(r"[a-z]+(?:[-'’][a-z]+)*", word)}


def page_ocr(document, digest, number):
    path = CACHE / f'{digest[:16]}-p{number}.tsv'
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        image = document[number-1].get_pixmap(dpi=300, colorspace=fitz.csGRAY, alpha=False).tobytes('png')
        result = subprocess.run([get_tesseract_cmd(), 'stdin', 'stdout', '-l', 'eng', '--psm', '3', 'tsv'],
                                input=image, capture_output=True, check=True)
        path.write_bytes(result.stdout)
    rows = csv.DictReader(io.StringIO(path.read_text(encoding='utf-8')), delimiter='\t', quoting=csv.QUOTE_NONE)
    scale = 72 / 300
    return [(fitz.Rect(int(r['left']), int(r['top']), int(r['left'])+int(r['width']), int(r['top'])+int(r['height'])) * scale,
             r['text'].strip(), float(r['conf'])) for r in rows if (r['text'] or '').strip()]


def corrections(page, readings, known):
    proposed = {}
    for x0, y0, x1, y1, text, *_ in page.get_text('words'):
        old = core(text)
        # Trailing digits are usually footnote markers printed in the source.
        if len(old) < 3 or old.lower() in known or re.fullmatch(r'[A-Za-z]+\d|[\d.,%-]+', old):
            continue
        if old in SKIP:
            continue
        box = fitz.Rect(x0, y0, x1, y1)
        overlap = lambda r: (r[0] & box).get_area() / max((r[0] | box).get_area(), 1)
        best = max(readings, key=overlap, default=None)
        new = None
        if best and overlap(best) >= .4 and best[2] >= 85:
            candidate = core(best[1])
            letters = re.sub(r'[^A-Za-z0-9]', '', old).lower()
            target = re.sub(r'[^A-Za-z]', '', candidate).lower()
            # Half a split word, or two joined words, cannot be fixed one-to-one.
            partial = (letters != target and letters in target) if old.isalpha() else False
            joined = len(letters) >= len(target) + 2 and '1' not in letters
            if candidate.lower() in known and candidate.replace('’', "'") != old and not partial and not joined and \
                    difflib.SequenceMatcher(None, old.lower(), candidate.lower()).ratio() >= .5:
                new = candidate
        proposed.setdefault(text, set()).add(text.replace(old, new, 1) if new else None)
    return {old: next(iter(new)) for old, new in proposed.items() if len(new) == 1 and None not in new}


def apply_checked(text, pairs):
    """Apply eye-checked corrections; a key may span words split by the source OCR."""
    used = {}
    for old, new in sorted(pairs.items(), key=lambda pair: -len(pair[0])):
        pattern = r'(?<!\S)' + r'\s+'.join(re.escape(part) for part in old.split()) + r'(?!\S)'
        text, count = re.subn(pattern, lambda _: new, text)
        if count:
            used[old] = new
    return text, used


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--book', type=int, choices=range(4, 9), required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    known = vocabulary()
    checked = json.loads(Path(__file__).with_name('legacy_word_corrections.json').read_text(encoding='utf-8'))
    titles, checked = checked['titles'], checked['pages']
    for test in range(1, 5):
        path = ROOT / f'resources/cambridge/c{args.book}/test-{test}/reading.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        paper = data['sources']['paper']
        if compute_sha256(ROOT / paper['path']) != paper['sha256']:
            raise ValueError('PDF hash does not match')
        changed = False
        with fitz.open(ROOT / paper['path']) as document:
            for passage in data['passages']:
                title = titles[f'{args.book}-{test}-{passage["number"]}']
                if passage['title'] != title:
                    passage['title'], changed = title, True
                for block in passage['blocks']:
                    number = block['source']['pdfPage']
                    fixes = corrections(document[number-1], page_ocr(document, paper['sha256'], number), known)
                    used = {}
                    def replace(match):
                        word = match[0]
                        if word in fixes:
                            used[word] = fixes[word]
                        return fixes.get(word, word)
                    block['text'] = re.sub(r'\S+', replace, block['text'])
                    pairs = checked.get(f'{args.book}-{number}', {})
                    block['text'], extra = apply_checked(block['text'], pairs)
                    used.update(extra)
                    # Capital I read as lower-case l; none of these is an English word.
                    for old in set(re.findall(r'\bl(?:t|n|s|f|nuit)\b', block['text'])):
                        block['text'] = re.sub(rf'\b{old}\b', 'I' + old[1:], block['text'])
                        used[old] = 'I' + old[1:]
                    # Specks from picture borders: lines without any word, then lone symbols.
                    lines = [line for line in block['text'].split('\n')
                             if not (re.search(r'[~\\]', line) and not re.search(r'[A-Za-z]{2}', line))]
                    cleaned = re.sub(r'(?<!\S)[~\\](?!\S) ?', '', '\n'.join(lines))
                    if cleaned != block['text']:
                        block['text'], changed = cleaned, True
                    done = {**block['source'].get('ocrCorrections', {}), **used}
                    for old in pairs.keys() - done.keys():
                        print(f'NOT FOUND C{args.book} pdf{number}: {old}', flush=True)
                    if used:
                        changed = True
                        block['source']['ocrCorrections'] = {**block['source'].get('ocrCorrections', {}), **used}
                        print(f'C{args.book} T{test} P{passage["number"]} pdf{number}', used, flush=True)
        if changed and args.apply:
            backup = ROOT / f'.cache/backups/reading-word-ocr/c{args.book}-t{test}-reading.json'
            backup.parent.mkdir(parents=True, exist_ok=True)
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            write(path, data)


if __name__ == '__main__':
    main()
