"""Rebuild the Cambridge 9-19 listening transcripts from two independent OCR readings.

The first import read these pages at 120 dpi and guessed the speakers. Here every page is read at higher
resolution by Tesseract and by Windows OCR. Words are placed by position (speaker, speech, margin question
tag) and accepted when both readings agree; the remaining choices are settled by vocabulary or by
listening_transcript_corrections.json, whose entries were checked against the page images. That file quotes
the transcripts, so it stays local. Report only, unless --apply is given.
"""
from __future__ import annotations

import argparse
import csv
import difflib
import io
import itertools
import json
import re
import statistics
import subprocess
from collections import Counter
from pathlib import Path

import cv2
import fitz
import numpy as np

from import_legacy_source_papers import ROOT, write
from repair_legacy_passage_ocr import CACHE, page_ocr
from ocr_extractor import get_tesseract_cmd

CHECKED = Path(__file__).with_name('listening_transcript_corrections.json')
WINDOWS = ROOT / '.cache/transcript-winocr'
CLEAN = ROOT / '.cache/transcript-noline'
DPI = 220
STRAIGHT = str.maketrans({'’': "'", '‘': "'", '“': '"', '”': '"', '—': '–'})
HEADING = re.compile(r'^(?:SECTION|PART)\s*([1-4Il])$', re.I)


def scan(document, number, dpi=300):
    pixels = document[number-1].get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
    return np.frombuffer(pixels.samples, np.uint8).reshape(pixels.height, pixels.stride)[:, :pixels.width]


def without_underlines(gray):
    """Erase the printed underlines, which spoil OCR exactly where the answers are."""
    line = cv2.morphologyEx((gray < 150).astype(np.uint8), cv2.MORPH_OPEN, np.ones((1, 70), np.uint8))
    line = cv2.dilate(line, np.ones((3, 9), np.uint8)) & (gray < 215).astype(np.uint8)
    result = gray.copy()
    result[line > 0] = 255
    above, below, ink = np.zeros_like(line), np.zeros_like(line), (result < 150).astype(np.uint8)
    for k in range(1, 6):
        above[k:] |= ink[:-k]
        below[:-k] |= ink[k:]
    # Keep letter strokes that cross the line.
    keep = (line > 0) & (above > 0) & (below > 0)
    result[keep] = gray[keep]
    return result


def prepare(document, digest, pages):
    """Fill the OCR caches: Tesseract and Windows OCR, each with and without the underlines."""
    for number in pages:
        page_ocr(document, digest, number)
        path = CLEAN / f'{digest[:16]}-p{number}.tsv'
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            image = cv2.imencode('.png', without_underlines(scan(document, number)))[1].tobytes()
            path.write_bytes(subprocess.run([get_tesseract_cmd(), 'stdin', 'stdout', '-l', 'eng', '--psm', '4', 'tsv'],
                                            input=image, capture_output=True, check=True).stdout)
    for folder, change in ((CLEAN, without_underlines), (WINDOWS, lambda gray: gray)):
        folder.mkdir(parents=True, exist_ok=True)
        todo = [n for n in pages if not (folder / f'{digest[:16]}-p{n}.txt').exists()]
        for number in todo:
            gray = change(scan(document, number))
            size = [round(x*DPI/300) for x in gray.shape[::-1]]
            cv2.imencode('.png', cv2.resize(gray, size, interpolation=cv2.INTER_AREA))[1].tofile(folder / f'{digest[:16]}-p{number}.png')
        if todo:
            subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                            str(Path(__file__).with_name('windows_ocr.ps1')), '-dir', str(folder)], check=True)
            for number in todo:
                (folder / f'{digest[:16]}-p{number}.png').unlink()


def tesseract_words(folder, digest, number):
    scale, words = 72 / 300, []
    for r in csv.DictReader(io.StringIO((folder/f'{digest[:16]}-p{number}.tsv').read_text(encoding='utf-8')), delimiter='\t', quoting=csv.QUOTE_NONE):
        if (r['text'] or '').strip():
            x, y, w, h = (int(r[k])*scale for k in ('left', 'top', 'width', 'height'))
            words.append((x, y, x+w, y+h, r['text'].strip().translate(STRAIGHT)))
    return words


def windows_words(folder, digest, number):
    scale, words = 72 / DPI, []
    for line in (folder/f'{digest[:16]}-p{number}.txt').read_text(encoding='utf-8-sig').splitlines():
        if line.count('\t') == 4:
            x, y, w, h, text = line.split('\t')
            words.append((int(x)*scale, int(y)*scale, (int(x)+int(w))*scale, (int(y)+int(h))*scale, text.translate(STRAIGHT)))
    return words


def skew(digest, number):
    """Slope of the printed lines, from Tesseract's own line grouping."""
    rows = {}
    for r in csv.DictReader(io.StringIO((CACHE/f'{digest[:16]}-p{number}.tsv').read_text(encoding='utf-8')), delimiter='\t', quoting=csv.QUOTE_NONE):
        if (r['text'] or '').strip() and int(r['height']) > 15:
            rows.setdefault((r['block_num'], r['par_num'], r['line_num']), []).append((int(r['left']), int(r['top'])+int(r['height'])))
    slopes = []
    for words in rows.values():
        if len(words) > 7:
            ends = [statistics.mean(y for _, y in part) for part in (words[:3], words[-3:])]
            slopes.append((ends[1]-ends[0]) / (words[-2][0]-words[1][0]))
    return statistics.median(slopes) if slopes else 0


def page_rows(readings, slope):
    """Group words into printed lines: [y, [words of reading 1], [words of reading 2], ...]."""
    middle = max((w[2] for words in readings for w in words), default=0) / 2

    def spread(words, tilt):
        ys = sorted((w[1]+w[3])/2 - tilt*w[0] for w in words)
        return sum(b-a for a, b in zip(ys, ys[1:]) if b-a < 1.5)

    # Windows OCR straightens a badly tilted page itself, so its words need no further correction.
    tilts = [0 if abs(slope) > .02 and spread(words, 0) < spread(words, slope) else slope for words in readings]
    items = sorted((((w[1]+w[3])/2 - tilts[n]*(w[0]-middle), n, w) for n, words in enumerate(readings) for w in words
                    if w[3]-w[1] <= 40 and not (w[3]-w[1] < 2.5 and w[2]-w[0] > 60)), key=lambda i: i[0])
    groups = []
    for y, n, word in items:
        if not groups or y-groups[-1][0][-1] > 2.2 or y-groups[-1][0][0] >= 7.5:
            groups.append(([y], *([] for _ in readings)))
        groups[-1][0].append(y)
        groups[-1][n+1].append(word)
    rows = []
    for ys, *words in groups:
        y = statistics.median(ys)
        if rows and y-rows[-1][0] < 5:
            for target, more in zip(rows[-1][1:], words):
                target.extend(more)
        else:
            rows.append([y, *words])
    for row in rows:
        for words in row[1:]:
            words.sort()
    return rows


def split_row(words, edge, names=()):
    """Speaker label, speech and margin tags of one reading of a line."""
    merged = []
    for word in words:
        # An ellipsis printed with spaces comes as separate dots.
        if re.fullmatch(r'\.+', word[4]) and merged and re.fullmatch(r'\.+', merged[-1][4]):
            merged[-1] = (*merged[-1][:2], *word[2:4], '...')
        else:
            merged.append((*word[:4], '...') if word[4] == '..' else word)
    words = merged
    words = [w for w in words if re.fullmatch(r'\.{3,}', w[4]) or not re.fullmatch(r"[_~.*'-]+", w[4])]
    tags = []
    for n in range(1, min(5, len(words)-1)+1):
        text = ' '.join(w[4] for w in words[-n:])
        if words[-n][0] > edge and words[-n][0]-words[-n-1][2] > 5 and \
                re.fullmatch(r"(?i)\W{0,4}(?:ex[ao]m\w*|[QO0G][\w.]{1,3}(?: \d)?(?: ?[/&,–-] ?[QO0G]?\w{1,2}(?: \d)?)* ?[&é]?)", text):
            words, tags = words[:-n], [re.sub(r'^\W+', '', text)]
            break
    label = None
    for n in range(1, min(4, len(words))+1):
        text = ' '.join(w[4] for w in words[:n])
        name = re.sub(r'[^A-Z0-9 ]', '', text.upper()).strip()
        # The speech starts in its own column, so a wide gap follows the name. Small capitals may be read as lower case.
        if text.endswith('?') and n == len(words) or n > 2 and re.search('[a-z]{3}', text) or words[0][0] > 130 or n < len(words) and words[n][0]-words[n-1][2] <= 5 or not re.match(r'\W?[A-Za-z]', text):
            continue
        if re.fullmatch(r"\W?[A-Za-z][A-Za-z.' ]*(?: ?\d)? ?[:;]\W?", text) or \
                any(difflib.SequenceMatcher(None, name, known).ratio() > .7 for known in names):
            label, words = name, words[n:]
            break
    return label, words, tags


def bare(word):
    return re.sub(r'[^a-z0-9]', '', word.lower())


def tidy_word(word):
    word = word.replace('|', 'I')
    word = re.sub(r"^[1l](?='(?:m|ll|ve|d)\b)", 'I', word)
    word = re.sub(r'^E(?=\d+[.,]?\d)', '£', word)
    word = re.sub(r'^0K\b', 'OK', word)
    word = re.sub(r'\bC02\b', 'CO2', word)
    return re.sub(r'\.{3,}|…', '...', word)


def between(tokens, before, after, size):
    """What another reading has between two agreed words, or None if that place is not clear."""
    plain = [bare(t) or t for t in tokens]
    starts = [n+1 for n, t in enumerate(plain) if t == before] if before else [0]
    places = {(s, e) for s in starts for e in ([n for n in range(s, min(s+size+4, len(plain))) if plain[n] == after][:1] if after else [len(plain)]) if e-s <= size+3}
    return tokens[slice(*places.pop())] if len(places) == 1 else None


def choose(lines, known, older=()):
    """Merge several readings of a line by majority at each place.

    Returns the words and the choices without a clear majority.
    """
    lines = [[tidy_word(w[4]) for w in words] for words in lines]
    first, second, *others = lines
    plain = [[bare(w) or w for w in words] for words in (first, second)]
    out, doubts = [], []
    good = lambda words: all(bare(w) in known or re.search(r'\d', w) or not bare(w) for w in words)
    for op, i, j, k, l in difflib.SequenceMatcher(None, *plain, autojunk=False).get_opcodes():
        places = [(first[i+n:i+n+1], second[k+n:k+n+1]) for n in range(j-i)] if op == 'equal' else [(first[i:j], second[k:l])]
        for n, (x, y) in enumerate(places):
            if x == y:
                out += x
                continue
            index = i+n+1 if op == 'equal' else j
            after = plain[0][index] if index < len(first) else ''
            following = first[index] if index < len(first) else ''
            before = bare(out[-1]) or out[-1] if out else ''
            size = max(len(x), len(y))
            found = [between(tokens, before, after, size) for tokens in others]
            if older and before and after:
                found.append(between(older, before, after, size))
            readings = [x, y] + [f for f in found if f is not None]
            groups = Counter(' '.join(map(bare, r)).strip() for r in readings)
            best = max(readings, key=lambda r: groups[' '.join(map(bare, r)).strip()] + (1.2 if good(r) and r else 0) - (1 if not r else 0))
            same = [r for r in readings if ' '.join(map(bare, r)).strip() == ' '.join(map(bare, best)).strip()]
            def quality(r):
                text = ' '.join(r)
                broken = bool(re.search(r"[_~*°«»<>\[\]{}\\=@§•]|[.,;:]['\",.;:]*[.,;:]$|\w[,;:][a-zA-Z]", text.replace('...', '')))
                return (not broken, not (text[-1:] in '.?!' and not text.endswith('...') and following[:1].islower()), sum(q == r for q in same))
            pick = max(same, key=quality)
            if pick[-1:] == ['.'] and sum(r[-1:] == ['...'] for r in readings) >= 2:
                pick = [*pick[:-1], '...']
            count = groups[' '.join(map(bare, best)).strip()]
            if not bare(' '.join(pick)):
                # Windows OCR reads an ellipsis as one dot or not at all.
                marks = Counter(''.join(r) for r in readings)
                pick = next(([m] for m in ('...', '–') if marks[m] >= 2), [])
            elif count < 3 and (count < 2 or not good(pick)) or count <= len(readings)/2 and op != 'equal':
                doubts.append((' '.join(x), ' '.join(y), ' '.join(pick), ' ¦ '.join(' '.join(f) if f is not None else '?' for f in found)))
            out += pick
    return out, doubts


def tag_numbers(readings, part, last):
    """Question numbers printed in the margin; their order settles digits that were misread."""
    options = []
    for text in (t for tags in readings for t in tags):
        if text.lower().startswith('ex'):
            continue
        # Drop the Q, which may itself be read as 0, then read the italic digits.
        text = re.sub(r'(^|[/&,–-] ?)[QO0G](?=\w)', r'\1', text)
        text = re.sub('9g|g9', '9', text).replace('é8', '8')
        text = text.translate(str.maketrans('IliJtOoSBqgé', '111110058996'))
        ends = [re.sub(r'\D', '', x) for x in re.split(r'[/&,–-]', text)]
        for alternative in (ends, [re.sub('^7(?=.)', '1', x) for x in ends], [x.replace('7', '1') for x in ends], [x[-2:] for x in ends]):
            numbers = [int(x) for x in alternative if x and (part-1)*10 < int(x) <= part*10]
            if len(numbers) == 2 and re.search(r'[–-]', text):
                numbers = list(range(numbers[0], numbers[1]+1))
            if numbers and len(numbers) >= sum(map(bool, ends)):
                options.append(numbers)
    return min(options, key=lambda n: (abs(n[0]-last-1) if n[0] > last else last-n[0]+.5), default=[])


def read_book(document, digest, pages):
    """All printed lines of the audioscript pages, in order, with test and part."""
    lines, test, part = [], 0, 0
    for number in pages:
        readings = (tesseract_words(CLEAN, digest, number), windows_words(CLEAN, digest, number),
                    tesseract_words(CACHE, digest, number), windows_words(WINDOWS, digest, number))
        rows = page_rows(readings, skew(digest, number))
        width, height = document[number-1].rect.width, document[number-1].rect.height
        ends = sorted(w[2] for _, first, *_ in rows for w in first[-1:] if len(first) > 7 and not re.match(r'[QO0G]\S{1,8}$', w[4]))
        edge = (ends[int(len(ends)*.6)] if ends else 400) - 4
        gaps = [b[0]-a[0] for a, b in zip(rows, rows[1:]) if 6 < b[0]-a[0] < 20]
        pitch = statistics.median(gaps) if gaps else 11.5
        previous = None
        for y, *words_read in rows:
            texts = [' '.join(w[4] for w in words).strip() for words in words_read]
            heading = next((m for t in texts if (m := HEADING.match(re.sub(r'\W+$', '', t)))), None)
            if heading:
                part = int(heading[1].replace('I', '1').replace('l', '1'))
                test += part == 1
                previous = None
                continue
            if any(re.fullmatch(r'(?:TEST|Test) ?\S{1,2}(?: \S)?|A?ud\S*pts\W*|\d{2,3}', t) for t in texts) and (y < height*.12 or y > height*.85 or 'TEST' in ' '.join(texts)):
                continue
            if y < height*.12 and any(max(difflib.SequenceMatcher(None, t, name).ratio() for name in ('Audioscripts', 'Tapescripts')) > .55 for t in texts):
                continue
            if not test or not any(re.search(r'[A-Za-z]{2}|\d', t) for t in texts):
                previous = previous if test else None
                if any(re.match(r'[-–_.]{5,}', t) for t in texts):
                    previous = None
                continue
            if all(re.fullmatch(r'\d{2,3}', t) for t in texts if t):
                continue
            # A single scrap that only one reading saw is dirt or part of a cut-off heading.
            if sum(bool(t) for t in texts) < 3 and max(len(t.split()) for t in texts) < 3 and not any(HEADING.match(t) for t in texts):
                continue
            lines.append({'test': test, 'part': part, 'page': number, 'y': y, 'gap': None if previous is None else y-previous,
                          'words': words_read, 'edge': edge, 'pitch': pitch, 'box': [pick(w[k] for r in words_read for w in r)/size for k, pick, size in ((1, min, height), (0, min, width), (3, max, height), (2, max, width))]})
            previous = y
    return lines


def corpus():
    """How many question papers use each word: reading passages and the corrected Cambridge 4-8 transcripts."""
    counts = Counter()
    for path in (*(ROOT/'resources/cambridge').glob('c*/test-*/reading.json'), *(ROOT/'resources/cambridge').glob('c[4-8]/test-*/audioscript.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        blocks = [b['text'] for p in data['passages'] for b in p['blocks']] if 'passages' in data else [s['text'] for p in data['parts'] for s in p['segments']]
        counts.update({bare(w) for w in re.split(r'[\s–/-]+', ' '.join(blocks).translate(STRAIGHT))})
    return counts


SMALL = set('a an and the to at in is of it for you be i up by on will me can as we that than its this so if not or from with but are was they my go'.split())
CONFUSED = {'a': 'g', 'v': 'y', 'q': 'g', 'o': 'p', 'c': 'g', 'i': 'j', 'm': 'rn', 'd': 'g', 'D': 'p', '0': 'o', 'u': 'a', '1': 'l', 'y': 'v', '4': 'd'}

# Real words that the reading passages happen not to use; respell() must leave them alone.
KEEP = set('''
adam ado adaptor afield alight aloud anu anya ashes ashore asleep attends atwell bedsit behaving breda bypass coats creek crow crude
crush curl curry curved dancer dear digits drone drums dump ed erin eve forma halland incompatible inconsistency indefinitely
indirectly indoors inexperienced inform informal informing inhabit insure intolerant invaluable invoice invoices isle logan luke
mango mayor offord onshore partan pasta playa projector sailor soda sous surgeon tailor thanking toby trucks tusks uncle updates updating
uphill upset upsetting upstairs vet washer washes withdrew wombat
'''.split())


def respell(word, counts):
    """Undo the scan's regular misreadings (g as a or q, y as v, p as o) and rejoin or split words."""
    core = re.sub(r"^\W+|\W+$", '', word)
    if core == 'l':
        return word.replace('l', 'I')
    if len(core) < 2 or counts[bare(core)] >= 2 or bare(core) in KEEP or re.search(r'\d[A-Z]|[A-Z]\d|[-–/@]', core) or core.isupper():
        return word
    base = re.sub(r"'(?:s|ll|re|ve|d|m|t)$", '', core)
    if counts[bare(base)] >= 2:
        return word
    spots = [n for n, c in enumerate(core) if c in CONFUSED]
    best = (1, None)
    for size in range(1, min(4, len(spots))+1):
        for chosen in itertools.combinations(spots, size):
            fixed = ''.join(CONFUSED[c] if n in chosen else c for n, c in enumerate(core))
            for form in (fixed, re.sub(r"'(?:s|ll|re|ve|d|m|t)$", '', fixed)):
                if counts[bare(form)] > best[0]:
                    best = (counts[bare(form)], fixed)
        if best[1]:
            return word.replace(core, best[1])
    for n in range(1, len(core)):
        left, right = core[:n], core[n:]
        if counts[bare(left)] >= 2 and counts[bare(right)] >= 2 and (left.lower() in SMALL and len(right) > 1 or right.lower() in SMALL and len(left) > 1) \
                and (min(len(left), len(right)) > 1 or left in {'a', 'A', 'I'} or right in {'a', 'I'}):
            return word.replace(core, f'{left} {right}')
    # Words that no question paper uses: only the endings are certain.
    if core[:1].islower():
        fixed = re.sub(r'(?<=[a-z]{2})in[aq]$', 'ing', re.sub(r'(?<=[bcdfghklmnprst])v$', 'y', core))
        return word.replace(core, fixed)
    return word


def finish(lines):
    """Repairs that need the neighbouring words: the tail of a comma is often lost."""
    text = '\n'.join(lines)
    text = re.sub(r"(?: [+•]| Q ?[\dIl?]*(?:/\d+)?| Q\d{3}Q\d+)+(?= Q\d[\d/]*(?:\n|$))", '', text)
    text = re.sub(r'\bE ?£?(?=\d)', '£', text)
    suffix = lambda n: 'th' if 10 < int(n) % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(int(n) % 10, 'th')
    text = re.sub(r'\b(\d{1,2})[\'"*™°]+\d?(?!\w)', lambda m: m[1]+suffix(m[1]), text)
    text = re.sub(r"(?m)(^|\s)\\?'m\b", r"\1I'm", text)
    text = re.sub(r"(?<!\.)(?<!\b[ap]\.m)(?<!\betc)(?<!\be\.g)(?<!\bi\.e)\.(?=(?: Q[\d/]+| Example)?\s[a-z])", ',', text)
    text = re.sub(r'(?mi)^([A-Z][A-Z ]+\d?): \1: (?:– )?', r'\1: ', text)
    text = re.sub(r"\bI See\b", 'I see', text)
    text = re.sub(r'(?m)^((?:[A-Z][A-Z ]+\d?: )?)[I"] (?=[A-Z][a-z])', r'\1', text)
    text = re.sub(r"\$0\b", 'so', text)
    text = re.sub(r'(?<=[a-z] )\.(?=[a-z])', '', text)
    text = re.sub(r"\b(it's)[.,](?= Q\d)", r'\1', text)
    text = re.sub(r'(?:– ?){2,}', '– ', text)
    text = re.sub(r'(?<=\w)\.\.\. \.\.\.', '...', text)
    text = re.sub(r'\. \.\.\.', ' ...', text)
    text = re.sub(r'(?m)^((?:[A-Z][A-Z ]+\d?: )?)– (?=[A-Z])', r'\1', text)
    text = re.sub(r'(?<=\w)- (?!(?:and|or|to)\b)(?=\w)', ' – ', text)
    return text.split('\n')


def older_text(book):
    """The first import's text by (test, part), as a third vote."""
    texts = {}
    for test in range(1, 5):
        folder = ROOT / f'resources/cambridge/c{book}/test-{test}/audioscript.json'
        backup = ROOT / f'.cache/backups/transcript-rebuild/c{book}-t{test}-audioscript.json'
        for part in json.loads((backup if backup.exists() else folder).read_text(encoding='utf-8'))['parts']:
            words = ' '.join(s['text'] for s in part['segments']).translate(STRAIGHT).split()
            texts[test, part['part']] = list(map(tidy_word, words))
    return texts


def build(lines, counts, checked, book, older):
    """Turn printed lines into speaker turns and paragraphs."""
    split = [[split_row(words, line['edge']) for words in line['words']] for line in lines]
    names = {}
    for line, readings in zip(lines, split):
        names.setdefault((line['test'], line['part']), Counter()).update(r[0] for r in readings if r[0])
    for place, seen in names.items():
        frequent = {n: c for n, c in seen.items() if c >= 4}
        # One engine may run a two-word name together.
        real = lambda n: ' ' in n and min(map(len, n.split())) > 1
        slip = lambda n, m: len(n) == len(m) and frequent[n]*3 < frequent[m] and all(a == b or {a, b} <= set('PDOQBRGC') for a, b in zip(n, m))
        names[place] = Counter({n: c for n, c in frequent.items() if not any(m != n and slip(n, m) or m != n and m.replace(' ', '') == n.replace(' ', '') and (real(m) or ' ' in n and not real(n)) for m in frequent)})
    split = [[split_row(words, line['edge'], names[line['test'], line['part']]) for words in line['words']] for line in lines]
    known = {w for w in counts if counts[w] >= 2}
    segments, doubts, last, speaker = [], [], 0, None
    tag_fixes = {(page, start): numbers for page, start, numbers in checked.get('tags', {}).get(f'c{book}', [])}
    used = set()
    for line, readings in zip(lines, split):
        place = (line['test'], line['part'])
        if not segments or place != segments[-1]['place']:
            last, speaker = (line['part']-1)*10, None
        label = None
        found = [r[0] for r in readings if r[0]]
        if found:
            label = max(names[place], key=lambda n: max(difflib.SequenceMatcher(None, n, f).ratio() for f in found), default=found[0])
            if max(difflib.SequenceMatcher(None, label, f).ratio() for f in found) < .6:
                label = Counter(found).most_common(1)[0][0]
            # A reading that missed the label still has it at the start of its speech.
        words, unsure = choose([r[1] for r in readings], known, older[place])
        text = ' '.join(respell(w, counts) for w in words).replace('_', '')
        numbers = tag_numbers([r[2] for r in readings], line['part'], last)
        for (page, start), fixed in tag_fixes.items():
            if page == line['page'] and text.startswith(start):
                numbers = fixed
                used.add((page, start))
        last = max([last, *numbers])
        if numbers:
            text += f" Q{'/'.join(map(str, numbers))}"
        elif any(t.lower().startswith('ex') for r in readings for t in r[2]):
            text += ' Example'
        doubts += [(line['page'], *d, text) for d in unsure]
        # Some books print paragraphs without a gap; then only the short last line shows the break.
        short = segments and len(segments[-1]['lines']) > 2 and segments[-1]['right'] < line['edge']*.85 and re.search(r'[.?!]$', segments[-1]['lines'][-1])
        new = short or label or not segments or segments[-1]['place'] != place or segments[-1]['page'] != line['page'] or (line['gap'] or 99) > line['pitch']*1.35
        if new:
            speaker = label or speaker
            segments.append({'place': place, 'page': line['page'], 'speaker': speaker, 'lines': [], 'box': line['box'][:], 'tags': [], 'label': bool(label)})
            if label:
                text = f'{label}: {text}'
        segments[-1]['lines'].append(text)
        segments[-1]['tags'] += numbers
        segments[-1]['right'] = max((r[1][-1][2] for r in readings if r[1]), default=0)
        segments[-1]['box'] = [f(a, b) for f, a, b in zip((min, min, max, max), segments[-1]['box'], line['box'])]
        segments[-1]['words'] = segments[-1].get('words', 0) + len(words)
        segments[-1]['unsure'] = segments[-1].get('unsure', 0) + len(unsure)
    for segment in segments:
        segment['lines'] = finish(segment['lines'])
    problems = [('unused tag fix', *k) for k in tag_fixes if k not in used]
    for page, old, new in checked.get('text', {}).get(f'c{book}', []):
        found = [(s, i) for s in segments if s['page'] == page for i, l in enumerate(s['lines']) for _ in range(l.count(old))]
        if len(found) != 1:
            problems.append((page, len(found), old))
        else:
            segment, i = found[0]
            segment['lines'][i] = segment['lines'][i].replace(old, new)
    for segment in segments:
        segment['lines'] = [line for line in segment['lines'] if line.strip()]
    return [s for s in segments if s['lines']], doubts, problems


def compact(text):
    return re.sub(r'[^a-z0-9]', '', re.sub(r'\bQ\d[\d/]*', '', text).lower())


def evidence_for(question, segments):
    """The turns that carry the question's printed tag, with enough around them to follow the answer."""
    place = [n for n, s in enumerate(segments) if question['number'] in s['questionRefs']]
    if not place:
        return None
    chosen = set(place)
    for n in place:
        text = segments[n]['text']
        # A short reply needs its question; an unfinished sentence needs the next segment.
        if segments[n]['speaker'] and len(text.split()) < 25 and n:
            chosen.add(n-1)
        if text.split('\n')[-1].endswith(f"Q{question['number']}") and not re.search(r'[.?!] Q[\d/]+$', text) and n+1 < len(segments):
            chosen.add(n+1)
    answers = [compact(a) for a in question.get('accepted') or [] if not re.fullmatch(r'[A-Za-z]|[ivxIVX]+', a.strip())]
    said = lambda numbers: any(a and a in compact(' '.join(segments[n]['text'] for n in sorted(numbers))) for a in answers)
    if answers and not said(chosen):
        first, last = min(place), max(place)
        for reach in ([last+1], [first-1], [last+1, last+2], [first-1, first-2], [last+1, last+2, last+3], [first-1, last+1]):
            wider = chosen | {n for n in reach if 0 <= n < len(segments)}
            if said(wider):
                chosen = wider
                break
    ordered = [segments[n] for n in sorted(chosen)]
    return {'segmentIds': [s['id'] for s in ordered], 'sourcePdfPage': segments[place[0]]['sourcePdfPages'][0]}


def update(transcript, listening, segments):
    """Put one test's segments into its transcript and point every question to them."""
    lost = []
    for part in transcript['parts']:
        number = part['part']
        part['segments'] = [{
            'id': f"c{transcript['book']}-t{transcript['test']}-p{number}-s{n:02}",
            'speaker': s['speaker'],
            'text': '\n'.join(s['lines']),
            'questionRefs': sorted(set(s['tags'])),
            'sourcePdfPages': [s['page']],
            'boundingBox': [round(min(1, max(0, x)), 4) for x in s['box']],
            'confidence': round(max(.5, 1 - s['unsure']/max(1, s['words'])), 4),
        } for n, s in enumerate((s for s in segments if s['place'][1] == number), 1)]
        part['speakers'] = sorted({s['speaker'] for s in part['segments'] if s['speaker']})
        part['sourcePdfPages'] = sorted({p for s in part['segments'] for p in s['sourcePdfPages']})
        for question in next(p for p in listening['parts'] if p['number'] == number)['questions']:
            question['transcriptEvidence'] = evidence_for(question, part['segments'])
            if not question['transcriptEvidence']:
                lost.append(question['number'])
    # A test may start at the foot of the page before the one the first import recorded.
    pages = sorted({p for part in transcript['parts'] for p in part['sourcePdfPages']})
    transcript['sourcePdfPages'] = pages
    for key in ('audioscriptPages', 'transcriptPdfPages'):
        if key in listening['sources']:
            listening['sources'][key] = pages
    # The tags are now read from the print instead of being interpolated.
    transcript['needsReview'] = [x for x in transcript['needsReview'] if x.get('type') != 'question-reference-position-interpolated']
    return lost


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--book', type=int, choices=range(9, 20), required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    folders = {t: ROOT / f'resources/cambridge/c{args.book}/test-{t}' for t in range(1, 5)}
    data = {t: [json.loads((folder/name).read_text(encoding='utf-8')) for name in ('audioscript.json', 'listening.json')] for t, folder in folders.items()}
    paper = data[1][1]['sources']['paper']
    pages = {n for transcript, _ in data.values() for n in transcript['sourcePdfPages']}
    pages = range(min(pages), max(pages)+1)
    document = fitz.open(ROOT / paper['path'])
    prepare(document, paper['sha256'], pages)
    checked = json.loads(CHECKED.read_text(encoding='utf-8'))
    segments, doubts, problems = build(read_book(document, paper['sha256'], pages), corpus(), checked, args.book, older_text(args.book))
    failed = bool(problems) or {s['place'] for s in segments} != {(t, p) for t in folders for p in range(1, 5)}
    lost = {t: update(*data[t], [s for s in segments if s['place'][0] == t]) for t in folders}
    failed = failed or any(lost.values())
    print(f'C{args.book}: {len(segments)} segments, {len(doubts)} choices without a clear majority, questions without evidence {lost}')
    for problem in problems:
        print('  NOT FOUND ONCE', problem)
    if failed:
        raise SystemExit(1)
    if args.apply:
        for test, folder in folders.items():
            for name, value in zip(('audioscript.json', 'listening.json'), data[test]):
                backup = ROOT / f'.cache/backups/transcript-rebuild/c{args.book}-t{test}-{name}'
                backup.parent.mkdir(parents=True, exist_ok=True)
                if not backup.exists():
                    backup.write_bytes((folder/name).read_bytes())
                write(folder/name, value)


if __name__ == '__main__':
    main()
