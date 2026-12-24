"""Import Cambridge 4–8 as complete original-page practice papers.

The displayed paper is rendered directly from the local PDF. OCR text is kept
for optional study/search, with provisional answer keys and source evidence.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import fitz

from legacy_answer_keys import corrected_key, column_rows
from ocr_extractor import compute_sha256
from skill_parsers import crop

ROOT = Path(__file__).resolve().parents[2]
ASSET_CACHE = {}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    temporary.replace(path)


def rows_of(page):
    return [r for r in column_rows(page, 0, 1) if .015 <= r['boundingBox'][0] < .94]


def reading_order_rows(page, bottom=.94):
    """Rows of an article page, reading each column in full before the next.

    A column region is a tall run of rows in which no word crosses one vertical
    gutter. Full-width titles, introductions and footnotes stay in place.
    """
    width, height = page.rect.width, page.rect.height
    words = [w for w in page.get_text('words') if .015 <= w[1] / height < bottom]
    best = None
    for step in range(35, 66):
        split = width * step / 100
        crossing = sorted((w[1] + w[3]) / 2 for w in words if w[0] < split - 1 and w[2] > split + 1)
        # Text that merely approaches the gutter with a normal word space also
        # crosses it in neighbouring rows, so only tall empty runs qualify.
        edges = [0, *crossing, height]
        for top, end in zip(edges, edges[1:]):
            inside = [w for w in words if top + 3 < (w[1] + w[3]) / 2 < end - 3]
            left = [w for w in inside if w[2] <= split + 1]
            right = [w for w in inside if w[0] >= split - 1]
            lines = [len({round((w[1] + w[3]) / 2 / 4) for w in side}) for side in (left, right)]
            if min(lines) < 10 or end - top < height * .2:
                continue
            gutter = min(w[0] for w in right) - max(w[2] for w in left)
            score = (min(lines), gutter)
            if best is None or score > best[0]:
                best = (score, split, top + 3, end - 3)
    rows = [r for r in rows_of(page) if r['boundingBox'][0] < bottom]
    if not best:
        return rows, False
    _, split, top, end = best
    # The last lines of a full-width introduction can happen to have a word space
    # at the gutter. They stay above the columns.
    line = lambda w: (w[1] + w[3]) / 2
    for y in sorted({line(w) for w in words if w[0] >= split - 1 and top < line(w) < end})[:12]:
        row = [w for w in words if abs(line(w) - y) < 3]
        left = [w[2] for w in row if w[2] <= split + 1]
        right = [w[0] for w in row if w[0] >= split - 1]
        if left and right and min(right) - max(left) < 7:
            top = max(top, y + 3)
    middle = lambda r: (r['boundingBox'][0] + r['boundingBox'][2]) / 2 * height
    inside = lambda r: top < middle(r) < end and .015 <= r['boundingBox'][0] < bottom
    ratio = split / width
    return ([r for r in rows if middle(r) <= top]
            + [r for r in column_rows(page, 0, ratio) if inside(r)]
            + [r for r in column_rows(page, ratio, 1) if inside(r)]
            + [r for r in rows if middle(r) >= end]), True


def section_heading(value):
    return re.match(r'^[S5$~]?ECT[I1l]ON([1-4Il])', re.sub(r'\s+', '', value), re.I)


def transcript_book(document, mapping):
    start = next(item['pdfPage'] for item in mapping['landmarks'] if item['kind'] == 'audioscripts')
    end = min(corrected_key(document, mapping['book'], 1, 'listening')['sourcePdfPage'], len(document)+1)
    tests = {test: {part: [] for part in range(1, 5)} for test in range(1, 5)}
    current_test, current_part = 0, 0
    for page_number in range(start, end):
        buckets = {}
        # Speech runs to the foot of some pages; the footer number is dropped below.
        for row in [r for r in column_rows(document[page_number-1], 0, 1) if r['boundingBox'][0] >= .015]:
            value = row['text'].strip()
            heading = section_heading(value)
            if heading:
                number = int(heading[1].replace('I', '1').replace('l', '1'))
                if number == 1:
                    current_test += 1
                current_part = number
                continue
            if not 1 <= current_test <= 4 or not current_part:
                continue
            if re.fullmatch(r'(?:Tape\s*scripts?|Test\s*[1-4]|\d{1,3})', value, re.I):
                continue
            buckets.setdefault((current_test, current_part), []).append(row)
        for (test, part), lines in buckets.items():
            refs = sorted({int(n) for line in lines for n in re.findall(r'\b[QO0]\s*(\d{1,2})\b', line['text'])
                           if (part-1)*10 < int(n) <= part*10})
            tests[test][part].append({'id': f'c{mapping["book"]}-t{test}-p{part}-page-{page_number}',
                'speaker': None, 'text': '\n'.join(line['text'] for line in lines),
                'questionRefs': refs, 'sourcePdfPages': [page_number],
                'boundingBox': [min(r['boundingBox'][0] for r in lines), min(r['boundingBox'][1] for r in lines),
                                max(r['boundingBox'][2] for r in lines), max(r['boundingBox'][3] for r in lines)],
                'confidence': None, 'method': 'source-text-layer'})
    if current_test != 4:
        raise ValueError(f'Transcript found {current_test} tests, expected 4')
    return tests


def source_assets(doc, numbers, output, prefix, question_numbers=None):
    if output not in ASSET_CACHE:
        ASSET_CACHE[output] = {}
        def visit(node):
            if isinstance(node, dict):
                if node.get('asset') and node.get('boundingBox') == [.025, .02, .955, .98]:
                    ASSET_CACHE[output][node['asset']] = node
                for value in node.values():
                    visit(value)
            elif isinstance(node, list):
                for value in node:
                    visit(value)
        for skill in ('reading', 'listening'):
            existing = output / (skill+'.json')
            if existing.exists():
                saved = json.loads(existing.read_text(encoding='utf-8'))
                if saved.get('sources', {}).get('paper', {}).get('sha256') == compute_sha256(Path(doc.name)):
                    visit(saved)
    result = []
    for number in sorted(set(numbers)):
        name = f'{prefix}-p{number}.png'
        previous = ASSET_CACHE[output].get('./assets/'+name)
        if previous and previous.get('sha256') == compute_sha256(output / 'assets' / name):
            asset = dict(previous)
        else:
            asset = crop(doc, number, [.025, .02, .955, .98], output, name)
            ASSET_CACHE[output][asset['asset']] = asset
        if question_numbers:
            asset['questionNumbers'] = question_numbers
        result.append(asset)
    return result


def passage_ranges(document, section):
    passages = []
    current = None
    for page_number in range(section['pdfStartPage'], section['pdfEndPage']+1):
        rows = rows_of(document[page_number-1])
        for index, row in enumerate(rows):
            heading = re.match(r'^READINGPASSAGE([123Il])$', re.sub(r'\s+', '', row['text']), re.I)
            if heading:
                number = int(heading[1].replace('I', '1').replace('l', '1'))
                if current and current['number'] == number:
                    continue
                following = ' '.join(r['text'] for r in rows[index+1:index+8])
                question_range = re.search(r'Questi[o0](?:n|11|ll)[s5]?\s+(\d+)\s*[-–—]\s*(\d+)', following, re.I)
                if not question_range:
                    raise ValueError(f'No source question range on PDF page {page_number}')
                current = {'number': number, 'questionRange': [int(question_range[1]), int(question_range[2])],
                           'pages': [], 'bodyPages': [], 'questionPages': [], 'blocks': [], 'questionStarted': False}
                passages.append(current)
            if current and re.match(r'^Questions?\s+\d+', row['text'].strip(), re.I):
                current['questionStarted'] = True
        if current:
            current['pages'].append(page_number)
            first_question = next((i for i, r in enumerate(rows)
                                   if re.match(r'^Questions?\s+\d+', r['text'].strip(), re.I)), len(rows))
            body_rows = rows[:first_question]
            numbered_rows = sum(bool(re.match(r'^\d{1,2}(?:[.)]?\s+|$)', r['text'].strip())) for r in rows)
            word_count = len(' '.join(r['text'] for r in body_rows).split())
            # Some articles number their paragraphs. Long running prose must
            # remain on the article side even when those labels resemble Q1–Q9.
            question_page = first_question < len(rows) or (numbered_rows >= 2 and word_count < 300)
            if question_page:
                current['questionPages'].append(page_number)
            if word_count > 100 and (numbered_rows < 2 or word_count >= 300):
                current['bodyPages'].append(page_number)
                bottom = rows[first_question]['boundingBox'][0] if first_question < len(rows) else .94
                ordered, columns = reading_order_rows(document[page_number-1], bottom)
                if sorted(' '.join(r['text'] for r in ordered).split()) != sorted(' '.join(r['text'] for r in body_rows).split()):
                    raise ValueError(f'Column ordering changed the words on PDF page {page_number}')
                if columns:
                    body_rows = ordered
                current['blocks'].append({'text': '\n'.join(r['text'] for r in body_rows),
                    'source': {'pdfPage': page_number, 'method': 'source-text-layer', 'boundingBox': [.045, 0, .94, 1]}})
    numbers = [n for p in passages for n in range(p['questionRange'][0], p['questionRange'][1]+1)]
    if len(passages) != 3 or numbers != list(range(1, 41)):
        raise ValueError(f'Source passage ranges are incomplete: {[(p["number"], p["questionRange"]) for p in passages]}')
    return passages


def listening_pages(document, section):
    question_pages, part_pages = {}, {part: [] for part in range(1, 5)}
    current_part = 1
    for page_number in range(section['pdfStartPage'], section['pdfEndPage']+1):
        rows = rows_of(document[page_number-1])
        for row in rows:
            value = row['text'].strip()
            heading = section_heading(value)
            if heading:
                current_part = int(heading[1].replace('I', '1').replace('l', '1'))
            match = re.match(r'^Questions?\s+(\d+)(?:\s*(?:[-–—&]|and)\s*(\d+))?', value, re.I)
            if match:
                first, last = int(match[1]), int(match[2] or match[1])
                if 1 <= first <= last <= 40:
                    for number in range(first, last+1):
                        question_pages[number] = page_number
        part_pages[current_part].append(page_number)
    for part, pages in part_pages.items():
        if not pages:
            raise ValueError(f'Listening Part {part} heading was not detected')
        for number in range((part-1)*10+1, part*10+1):
            question_pages.setdefault(number, pages[0])
    return question_pages, part_pages


def independent_groups(key):
    result = {}
    for numbers in key['multiAnswerGroups']:
        accepted = key['answers'][str(numbers[0])]['accepted'] or []
        choices = [[value] for value in accepted]
        # These two groups have several valid phrases for one answer concept.
        if any('music' in value or value == 'tapes' for value in accepted):
            choices = [[v for v in accepted if v not in ('photos', 'photographs')], ['photos', 'photographs']]
        elif 'sensory leakage' in accepted:
            choices = [['sensory leakage'], [v for v in accepted if v != 'sensory leakage']]
        elif 'physical chemistry' in accepted:
            choices = [[v for v in accepted if v.startswith('physical chemistry')], ['thermodynamics']]
        for number in numbers:
            result[number] = {'numbers': numbers, 'choices': choices}
    return result


def import_book(book):
    mapping = json.loads((ROOT / f'resources/page-maps/cambridge-{book:02}.json').read_text(encoding='utf-8'))
    paper = mapping['source']
    pdf_path = ROOT / paper['path']
    if compute_sha256(pdf_path) != paper['sha256']:
        raise ValueError('PDF hash does not match source map')
    manifest = json.loads((ROOT / 'resources/import-manifest.json').read_text(encoding='utf-8'))
    audio_source = next(item for item in manifest['books'] if item['book'] == book)['audio']
    with fitz.open(pdf_path) as document:
        transcripts = transcript_book(document, mapping)
        for test in range(1, 5):
            output = ROOT / f'resources/cambridge/c{book}/test-{test}'
            common = {'schemaVersion': 1, 'book': book, 'test': test, 'variant': 'academic',
                      'verified': False, 'status': 'needs-review'}
            reading_key = corrected_key(document, book, test, 'reading')
            reading_groups = independent_groups(reading_key)
            section = mapping['tests'][str(test)]['reading']
            source_passages = passage_ranges(document, section)
            old_path = output / 'reading.json'
            old = json.loads(old_path.read_text(encoding='utf-8')) if old_path.exists() else {}
            passages = []
            for original in source_passages:
                first, last = original['questionRange']
                previous = next((p for p in old.get('passages', []) if p['number'] == original['number']), {})
                questions = []
                for number in range(first, last+1):
                    answer = reading_key['answers'][str(number)]
                    if number in reading_groups:
                        answer['orderIndependentGroup'] = reading_groups[number]
                    questions.append({'id': f'q{number}', 'number': number,
                        'prompt': '请按右侧原卷图片中的对应题号作答。', 'answer': answer,
                        'source': {'pdfPage': original['pages'][0], 'method': 'original-page-image'},
                        'needsReview': []})
                all_assets = source_assets(document, original['pages'], output, 'reading-original')
                body_assets = [a for a in all_assets if a['sourcePdfPage'] in original['bodyPages']]
                question_assets = [a for a in all_assets if a['sourcePdfPage'] in original['questionPages']]
                if not question_assets:
                    raise ValueError(f'Reading question images were not detected: C{book} T{test} P{original["number"]}')
                if not original['blocks'] or not body_assets:
                    raise ValueError(f'Reading source body is missing: C{book} T{test} P{original["number"]}')
                passages.append({'number': original['number'], 'title': previous.get('title') or f'Reading Passage {original["number"]}',
                    'sourceDisplay': 'image', 'assets': body_assets, 'blocks': original['blocks'],
                    'groups': [{'id': f'source-{first}-{last}', 'questionRange': [first, last], 'type': 'source-paper',
                        'context': '按原卷题组说明作答。题目及选项完整保留在原卷图片中。',
                        'assets': question_assets, 'questions': questions, 'options': []}]})
            reading = {**common, 'id': f'c{book}-t{test}-reading', 'skill': 'reading',
                'sources': {'paper': paper, 'questionPdfPages': list(range(section['pdfStartPage'], section['pdfEndPage']+1)),
                            'answerPdfPages': [reading_key['sourcePdfPage']]},
                'passages': passages, 'answerKey': reading_key['answers'], 'detectedScoringPoints': 40,
                'expectedScoringPoints': 40, 'needsReview': [{'type': 'source-ocr-answer-review'}, *reading_key['needsReview']]}
            write(old_path, reading)

            listening_key = corrected_key(document, book, test, 'listening')
            listening_groups = independent_groups(listening_key)
            section = mapping['tests'][str(test)]['listening']
            question_pages, part_pages = listening_pages(document, section)
            script_parts = [{'part': part, 'title': f'Part {part}', 'segments': transcripts[test][part],
                             'sourcePdfPages': sorted({n for s in transcripts[test][part] for n in s['sourcePdfPages']})}
                            for part in range(1, 5)]
            if any(not part['segments'] for part in script_parts):
                raise ValueError(f'Incomplete transcript C{book} T{test}')
            transcript = {'schemaVersion': 1, 'book': book, 'test': test, 'skill': 'listening',
                'sourcePdfPages': sorted({n for p in script_parts for n in p['sourcePdfPages']}),
                'parts': script_parts, 'needsReview': [{'type': 'transcript-source-ocr-review'}]}
            write(output / 'audioscript.json', transcript)
            parts, audio = [], {}
            for part in range(1, 5):
                questions = []
                for number in range((part-1)*10+1, part*10+1):
                    key = listening_key['answers'][str(number)]
                    accepted = key['accepted'] or []
                    group = listening_groups.get(number)
                    is_letter = bool(accepted) and all(re.fullmatch(r'[A-O]', a) for a in accepted)
                    numbers = group['numbers'] if group else [number]
                    letter_options = None
                    if is_letter:
                        text = document[question_pages[number]-1].get_text()
                        letters = [m[1].upper() for m in re.finditer(r'(?m)^\s*([A-O])\b', text, re.I)]
                        last_letter = max(letters, default='C')
                        letter_options = [{'value': chr(n), 'label': chr(n)} for n in range(ord('A'), ord(last_letter)+1)]
                        if any(a not in [option['value'] for option in letter_options] for a in accepted):
                            # A missing text-layer option must never make its
                            # answer impossible to enter. The image has the list.
                            is_letter = False
                            letter_options = None
                    evidence = [s for s in transcripts[test][part] if number in s['questionRefs']]
                    questions.append({'id': f'q{number}', 'number': number, 'numbers': numbers,
                        'type': ('multiple' if is_letter else 'multiple-text') if group else ('single' if is_letter else 'text'),
                        'prompt': '请按上方原卷图片中的对应题号作答。', 'options': letter_options,
                        'maxChoices': len(numbers), 'accepted': accepted,
                        'acceptedChoices': group['choices'] if group else None,
                        'answer': {'official': accepted[0] if accepted else None, 'variants': accepted,
                            'rawOcr': key['rawOcr'], 'sourcePdfPage': listening_key['sourcePdfPage'],
                            'boundingBox': key['source']['boundingBox'], 'orderMatters': not bool(group), 'confidence': None},
                        'transcriptEvidence': {'segmentIds': [s['id'] for s in evidence],
                            'sourcePdfPage': evidence[0]['sourcePdfPages'][0]} if evidence else None,
                        'source': {'pdfPage': question_pages[number], 'method': 'original-page-image',
                            'boundingBox': [.025, .02, .955, .98]}, 'needsReview': []})
                parts.append({'number': part, 'title': f'Part {part}', 'instruction': f'Questions {(part-1)*10+1}–{part*10}',
                    'type': f'listening-part-{part}', 'questions': questions,
                    'assets': source_assets(document, part_pages[part], output, 'listening-original')})
                audio_item = audio_source[str(test)][str(part)]
                audio[part] = audio_item
            listening = {**common, 'id': f'c{book}-t{test}-listening', 'skill': 'listening', 'sourceDisplay': 'image',
                'sources': {'paper': paper, 'questionPdfPages': list(range(section['pdfStartPage'], section['pdfEndPage']+1)),
                    'answerPdfPages': [listening_key['sourcePdfPage']], 'transcriptPdfPages': transcript['sourcePdfPages']},
                'parts': parts, 'audio': audio, 'needsReview': [{'type': 'source-ocr-answer-review'}, *listening_key['needsReview']]}
            write(output / 'listening.json', listening)
            checks = []
            def check(name, passed, detail=''):
                checks.append({'name': name, 'passed': bool(passed), 'detail': detail})
            check('source_pdf_sha256', compute_sha256(pdf_path) == paper['sha256'])
            for skill, data in [('reading', reading), ('listening', listening)]:
                qs = ([q for p in data['passages'] for g in p['groups'] for q in g['questions']]
                      if skill == 'reading' else [q for p in data['parts'] for q in p['questions']])
                check(skill+'_questions_1_to_40', sorted(q['number'] for q in qs) == list(range(1, 41)))
                check(skill+'_answers_present', all(q.get('answer', {}).get('accepted') if skill == 'reading' else q.get('accepted') for q in qs))
                assets = ([a for p in data['passages'] for a in p['assets']] + [a for p in data['passages'] for g in p['groups'] for a in g['assets']]
                          if skill == 'reading' else [a for p in data['parts'] for a in p['assets']])
                check(skill+'_original_image_hashes', all(compute_sha256(output / a['asset']) == a['sha256'] for a in assets))
            check('audio_sha256_all_four_parts', all(compute_sha256(ROOT / item['path']) == item['sha256'] for item in audio.values()))
            check('transcript_four_nonempty_parts', len(script_parts) == 4 and all(p['segments'] for p in script_parts))
            check('question_options_allow_reference_answers', all(not q['options'] or all(a in [o['value'] for o in q['options']] for a in q['accepted']) for p in parts for q in p['questions']))
            failed = sum(not item['passed'] for item in checks)
            report = {'schemaVersion': 1, 'book': book, 'test': test, 'scope': 'structural-source-integrity',
                'status': 'FAILED' if failed else 'PASSED', 'verified': False, 'officialAccuracyVerified': False,
                'checksTotal': len(checks), 'checksPassed': len(checks)-failed, 'checksFailed': failed,
                'checks': checks, 'note': 'Structural checks do not confirm every OCR answer. The original page images are authoritative.'}
            write(output / 'validation-report.json', report)
            if failed:
                raise ValueError(f'Source integrity checks failed: C{book} T{test}')
            print(f'C{book} T{test}: reading/listening source pages imported; keys remain provisional', flush=True)
    if compute_sha256(pdf_path) != paper['sha256']:
        raise RuntimeError('Source PDF was modified')


def refresh_passages(book, apply=False):
    """Update article text only; questions, answers, titles and images stay."""
    mapping = json.loads((ROOT / f'resources/page-maps/cambridge-{book:02}.json').read_text(encoding='utf-8'))
    pdf_path = ROOT / mapping['source']['path']
    if compute_sha256(pdf_path) != mapping['source']['sha256']:
        raise ValueError('PDF hash does not match source map')
    with fitz.open(pdf_path) as document:
        for test in range(1, 5):
            path = ROOT / f'resources/cambridge/c{book}/test-{test}/reading.json'
            data = json.loads(path.read_text(encoding='utf-8'))
            changed = []
            for passage, fresh in zip(data['passages'], passage_ranges(document, mapping['tests'][str(test)]['reading']), strict=True):
                pages = lambda blocks: [b['source']['pdfPage'] for b in blocks]
                if pages(passage['blocks']) != pages(fresh['blocks']):
                    raise ValueError(f'Article pages differ: C{book} T{test} P{passage["number"]}')
                for block, new in zip(passage['blocks'], fresh['blocks']):
                    if block['text'] != new['text']:
                        same = sorted(block['text'].split()) == sorted(new['text'].split())
                        changed.append((passage['number'], new['source']['pdfPage'], 'order' if same else 'WORDS DIFFER'))
                        block['text'] = new['text']
            if changed and apply:
                backup = ROOT / f'.cache/backups/reading-column-order/c{book}-t{test}-reading.json'
                backup.parent.mkdir(parents=True, exist_ok=True)
                if not backup.exists():
                    backup.write_bytes(path.read_bytes())
                write(path, data)
            print(f'C{book} T{test}: {changed}', flush=True)


def refresh_answers(book, apply=False):
    """Update accepted answers only, from the reviewed key pages."""
    mapping = json.loads((ROOT / f'resources/page-maps/cambridge-{book:02}.json').read_text(encoding='utf-8'))
    pdf_path = ROOT / mapping['source']['path']
    if compute_sha256(pdf_path) != mapping['source']['sha256']:
        raise ValueError('PDF hash does not match source map')
    with fitz.open(pdf_path) as document:
        for test in range(1, 5):
            for skill in ('listening', 'reading'):
                key = corrected_key(document, book, test, skill)
                groups = independent_groups(key)
                path = ROOT / f'resources/cambridge/c{book}/test-{test}/{skill}.json'
                data = json.loads(path.read_text(encoding='utf-8'))
                changed = []
                questions = ([q for p in data['parts'] for q in p['questions']] if skill == 'listening' else
                             [q for p in data['passages'] for g in p['groups'] for q in g['questions']])
                for question in questions:
                    number = question['number']
                    accepted, group = key['answers'][str(number)]['accepted'], groups.get(number)
                    before = question['accepted'] if skill == 'listening' else question['answer']['accepted']
                    if before == accepted:
                        continue
                    changed.append((number, before, accepted))
                    if skill == 'listening':
                        question['accepted'] = accepted
                        question['answer'].update(official=accepted[0], variants=accepted)
                        if group:
                            question['acceptedChoices'] = group['choices']
                    else:
                        for answer in (question['answer'], data['answerKey'][str(number)]):
                            answer['accepted'] = accepted
                            if group:
                                answer['orderIndependentGroup'] = group
                if changed and apply:
                    backup = ROOT / f'.cache/backups/legacy-answers/c{book}-t{test}-{skill}.json'
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    if not backup.exists():
                        backup.write_bytes(path.read_bytes())
                    write(path, data)
                for number, before, accepted in changed:
                    print(f'C{book} T{test} {skill} Q{number}: {before} -> {accepted}', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--book', type=int, choices=range(4, 9), required=True)
    parser.add_argument('--passages-only', action='store_true', help='report article text changes only')
    parser.add_argument('--apply', action='store_true', help='with --passages-only or --answers-only, back up and write')
    parser.add_argument('--answers-only', action='store_true', help='report accepted-answer changes only')
    args = parser.parse_args()
    if args.apply and not (args.passages_only or args.answers_only):
        parser.error('--apply requires --passages-only or --answers-only')
    if args.answers_only:
        refresh_answers(args.book, args.apply)
    elif args.passages_only:
        refresh_passages(args.book, args.apply)
    else:
        import_book(args.book)


if __name__ == '__main__':
    main()
