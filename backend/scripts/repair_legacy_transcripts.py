"""Correct OCR errors in the Cambridge 4-8 listening transcripts.

The PDFs' embedded text layer is itself OCR and is worst on the underlined answers. General rules fix
speaker labels, spelled-out names, dashes and margin question tags; everything else comes from
legacy_transcript_corrections.json, whose entries were checked against the page images. That file quotes
the transcripts, so it stays local. Then question references and transcript evidence are rebuilt.
Report only, unless --apply is given. Rerun after import_legacy_source_papers.py.
"""
from __future__ import annotations

import argparse
import difflib
import itertools
import json
import re
from collections import Counter
from pathlib import Path

from import_legacy_source_papers import ROOT, write

CHECKED = Path(__file__).with_name('legacy_transcript_corrections.json')
# How the text layer misreads the digits of a margin tag; J stands for either 1 or 3.
DIGITS = {'l': '1', 'I': '1', '/': '1', 'J': '13', 'O': '0', 'S': '5', 'B': '8'}
NUMBER = 'oh|zero|one|two|three|four|five|six|seven|eight|nine|double'
SPELLED = re.compile(r'(?<![\w-])[A-Z0-9](?: ?- ?[A-Z0-9])+(?![\w-])')
MARGIN = r'{q} ?([\dlIJOSB/]{{1,2}}(?: [\dlIJO])?)((?: ?[/&-] ?\d{{1,2}})*)(?!\S)'
TAG = re.compile(r'\bQ(\d{1,2})((?: ?[/&,–-] ?Q?\d{1,2})*)(?![\w.])')


def spelled(match):
    value = match[0].replace(' ', '')
    if value.count('-') < 2:
        return match[0]
    letters = sum(c.isalpha() for c in value)
    return value.replace('0', 'O').replace('1', 'I') if letters > sum(c.isdigit() for c in value) else value


def tidy(text):
    """Changes that hold for every transcript page."""
    text = re.sub(r'\.(?: ?\.){2,}', '...', text)
    text = re.sub(r"(\w)' (m|s|ll|ve|d|re|t)\b(?!')", r"\1'\2", text)
    text = re.sub(r"(\w) '(re|ll|ve)\b", r"\1'\2", text)
    text = re.sub(r'\burn\b', 'um', re.sub(r'\bUrn\b', 'Um', text))
    text = re.sub(r'(?m)^-{5,}.*$', '', text)  # A printed rule between two recordings.
    text = SPELLED.sub(spelled, text)
    text = re.sub(rf'\b({NUMBER})(?: ?-+ ?)(?=(?:{NUMBER})\b)', r'\1-', text)
    # A dash loses one or both of its spaces; "two- and three-star" keeps its hyphen.
    text = re.sub(r'(?<=[\w)?!])- (?!(?:and|or|to)\b|Q[\dlIJOSB])(?=[\w\'"£€])', ' – ', text)
    text = re.sub(r'(?<=\S) -(?=[A-Za-z])', ' – ', text)
    text = re.sub(r'(?<=\S) --? (?=\S)', ' – ', text)
    text = re.sub(r'(?m)(?<=\S) -$', ' –', text)
    lines = []
    for line in text.split('\n'):
        words = [w for w in line.split(' ') if w and not re.fullmatch(r'[·•~\\^_*]', w)]
        if words:
            lines.append(' '.join(words))
    return '\n'.join(lines)


def fix_tags(texts, part, book):
    """Read the question tags at line ends, using their printed order to settle unclear digits."""
    q, seen, last = '[QO0]' if book == 8 else 'Q', set(), (part-1)*10  # The C8 text layer prints Q as 0.
    one = MARGIN.format(q=q)

    def read(match):
        nonlocal last
        options = {int(''.join(d)) for d in itertools.product(*(DIGITS.get(c, c) for c in match[1].replace(' ', '')))}
        options = sorted(n for n in options if (part-1)*10 < n <= part*10)
        if not options:
            return match[0]
        number = next((n for n in options if n >= last and n not in seen), options[0])
        seen.add(number)
        last = max(last, number)
        return f'Q{number}{match[2]}'

    def line_fix(line):
        tail = re.search(rf'(?<!\S)(?:{one.replace("(", "(?:").replace("(?:?:", "(?:").replace("(?:?!", "(?!")}\s*)+$', line)
        return line[:tail.start()] + re.sub(one, read, tail[0]) if tail else line
    return ['\n'.join(line_fix(line) for line in text.split('\n')) for text in texts]


def label_of(line):
    match = re.match(r"([^:]{1,24}?) ?:(?=\s|\.?$|\.\s)\.?", line)
    return match


def fix_speakers(texts):
    """Speaker names are small capitals, which the text layer often splits or misreads."""
    # The numeral in STUDENT 1 is often read as a capital I.
    texts = [re.sub(r'(?m)^(STUDENT|SPEAKER) I(?= ?:)', r'\1 1', text) for text in texts]
    texts = [re.sub(r'(?m)^suE:\.?', 'SUE:', text) for text in texts]
    texts = [re.sub(r'(?m)^([A-Z][A-Z ]*(?: \d)?) :', r'\1:', text) for text in texts]
    counts = Counter(m[1] for text in texts for line in text.split('\n') if (m := label_of(line)) and m[1].isupper())
    known = {name for name, n in counts.items() if n >= 2 and re.fullmatch(r'[A-Z]{2}[A-Z ]*(?: \d)?', name)
             and not re.search(r'\b(?!DR\b|MR\b|MS\b)[A-Z]{1,2}$|^(?!DR |MR |MS )[A-Z]{1,3} (?!\d)', name)}
    squash = lambda value: re.sub(r'[^A-Z0-9]', '', value.upper())
    changes = Counter()

    def line_fix(line):
        match = label_of(line)
        if not match or match[1] in known or not match[1].strip():
            return line
        name = squash(match[1])
        best = max(known, key=lambda k: difflib.SequenceMatcher(None, name, squash(k)).ratio(), default=None)
        capitals = sum(c.isupper() for c in match[1]) >= 2
        if not best or not capitals or difflib.SequenceMatcher(None, name, squash(best)).ratio() < .72 or name[-1:].isdigit() != best[-1].isdigit():
            return line
        changes[f'{match[0]} -> {best}:'] += 1
        return best + ':' + line[match.end():]
    return ['\n'.join(line_fix(line) for line in text.split('\n')) for text in texts], changes


def apply_checked(text, pairs):
    """Replace each checked fragment once, keeping the line breaks inside it.

    An empty fragment is a last line that the importer used to cut off with the page footer.
    """
    missing = []
    for old, new in pairs:
        if not old:
            rest, _, last = text.rpartition('\n')
            # After a fresh import the line is present, perhaps with an OCR error.
            text = f'{rest if difflib.SequenceMatcher(None, last, new).ratio() > .9 else text}\n{new}'
            continue
        parts = old.split()
        pattern = r'(?<!\S)' + r'(\s+)'.join(map(re.escape, parts)) + r'(?!\S)'
        found = re.findall(pattern, text)
        if len(found) != 1:
            missing.append((len(found), old))
            continue

        def put(match):
            gaps, words = list(match.groups()), new.split()
            if len(gaps) != len(words) - 1:
                gaps = [' '] * (len(words)-1)
                if gaps and '\n' in match[0]:
                    gaps[min(len(gaps)-1, len(match[0].split('\n')[0].split())-1)] = '\n'
            return ''.join(w + g for w, g in zip(words, gaps + ['']))
        text = re.sub(pattern, put, text)
    return '\n'.join(line.strip() for line in text.split('\n') if line.strip()), missing


def references(text, part):
    """Question tags printed in the margin, including shared ones such as Q18/19/20 and Q25-27."""
    numbers = set()
    for first, rest in TAG.findall(text):
        values = [int(first), *map(int, re.findall(r'\d{1,2}', rest))]
        if re.search(r'[–-]', rest):
            values = list(range(values[0], values[-1]+1))
        numbers.update(n for n in values if (part-1)*10 < n <= part*10)
    return sorted(numbers)


def repair(transcript, checked, book):
    """Return problems and speaker changes; the transcript is corrected in place."""
    segments = [(p['part'], s) for p in transcript['parts'] for s in p['segments']]
    texts, speakers = fix_speakers([tidy(s.get('originalText', s['text'])) for _, s in segments])
    texts = [text for number in range(1, 5)
             for text in fix_tags([text for (part, _), text in zip(segments, texts) if part == number], number, book)]
    problems = []
    for (part, segment), text in zip(segments, texts):
        text, missing = apply_checked(text, checked.get(segment['id'], []))
        problems += [(segment['id'], *m) for m in missing]
        if text != segment['text']:
            segment.setdefault('originalText', segment['text'])
            segment['text'] = text
        segment['questionRefs'] = references(text, part)
    return problems, speakers


def refresh_evidence(listening, transcript):
    changed = []
    segments = {p['part']: p['segments'] for p in transcript['parts']}
    for part in listening['parts']:
        for question in part['questions']:
            found = [s for s in segments[part['number']] if question['number'] in s['questionRefs']]
            evidence = {'segmentIds': [s['id'] for s in found], 'sourcePdfPage': found[0]['sourcePdfPages'][0]} if found else None
            if evidence != question.get('transcriptEvidence'):
                changed.append((question['number'], question.get('transcriptEvidence'), evidence))
                question['transcriptEvidence'] = evidence
    return changed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--book', type=int, choices=range(4, 9), required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    checked = json.loads(CHECKED.read_text(encoding='utf-8'))
    failed = False
    for test in range(1, 5):
        folder = ROOT / f'resources/cambridge/c{args.book}/test-{test}'
        transcript = json.loads((folder/'audioscript.json').read_text(encoding='utf-8'))
        listening = json.loads((folder/'listening.json').read_text(encoding='utf-8'))
        problems, speakers = repair(transcript, checked, args.book)
        evidence = refresh_evidence(listening, transcript)
        lost = [n for n, _, new in evidence if new is None]
        without = [q['number'] for p in listening['parts'] for q in p['questions'] if not q.get('transcriptEvidence')]
        print(f'C{args.book} T{test}: evidence changed {len(evidence)}, lost {lost}, without evidence {without}; speakers {dict(speakers)}')
        for problem in problems:
            print('  NOT FOUND ONCE', problem)
        failed = failed or bool(problems or lost)
        if args.apply and not problems and not lost:
            for name, value in (('audioscript.json', transcript), ('listening.json', listening)):
                backup = ROOT / f'.cache/backups/transcript-ocr/c{args.book}-t{test}-{name}'
                backup.parent.mkdir(parents=True, exist_ok=True)
                if not backup.exists():
                    backup.write_bytes((folder/name).read_bytes())
                write(folder/name, value)
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
