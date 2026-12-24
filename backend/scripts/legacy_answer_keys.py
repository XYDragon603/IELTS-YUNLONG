"""Read Cambridge 4–8 answer columns with their actual source coordinates.

The PDF text layer is an OCR layer: results remain provisional and retain raw
text, page coordinates and numbering repairs for comparison with the page.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[2]
ANSWER_STARTS = {4: 155, 5: 155, 6: 154, 7: 159, 8: 153}

# These entries were compared with rendered source rows, including the six
# roman numeral "i" answers omitted by the embedded OCR layer.
CORRECTIONS = {
    (8, 1, 'reading', 37): ['human involvement'],
    (8, 1, 'reading', 40): ['big enough', 'large enough'],
    (8, 2, 'listening', 39): ['D'],
    (8, 2, 'reading', 3): ['labour-intensive', 'labor-intensive'],
    (8, 2, 'reading', 37): ['clothing'],
    (7, 1, 'reading', 17): ['i'],
    (7, 2, 'listening', 8): ['work', 'to work', 'travel to work', 'travelling to work', 'traveling to work'],
    (7, 2, 'listening', 27): ['1882-83', '1882-1883', '1882 to 83', '1882 to 1883'],
    (7, 2, 'listening', 38): ['vision'],
    (7, 3, 'reading', 12): ['O'],
    (7, 4, 'listening', 19): ['biology lesson'],
    (7, 4, 'reading', 11): ['glider', 'modern glider'],
    (6, 1, 'listening', 6): ['1'],
    # Printed as "from ____ to ____" and "for ____ and ____": the joined two-gap answer must be accepted as well.
    (6, 1, 'listening', 7): [f'{a}{j}{b}' for j in (', ', ' to ') for a in ('10', '10 am', '10am', '10.00', '10:00') for b in ('4.30', '4.30 pm', '4.30pm', '4:30', '4:30 pm', '4:30pm')],
    (6, 1, 'listening', 19): ['Monday, Thursday', 'Monday and Thursday', 'Thursday, Monday', 'Thursday and Monday'],
    (6, 3, 'listening', 2): ['27.01.1973', '27.1.1973', '27/01/1973', '27/1/1973', '27-01-1973', '27 January 1973', '27th January 1973', 'January 27 1973', 'January 27th 1973', 'January 27, 1973', 'January 27th, 1973'],
    (6, 1, 'reading', 13): ['2 per cent', '2%', 'by 2 per cent', 'by 2%'],
    (6, 1, 'reading', 27): ['i'],
    (6, 1, 'reading', 29): ['iii'],
    (6, 1, 'reading', 30): ['vii'],
    (6, 1, 'reading', 32): ['ii'],
    (6, 2, 'listening', 21): ['catalogs', 'catalogues'],
    (6, 2, 'reading', 1): ['ii'],
    (6, 2, 'reading', 4): ['i'],
    (6, 3, 'listening', 10): ['internet'],
    (6, 3, 'reading', 15): ['iii'],
    (6, 4, 'listening', 5): ['10 minutes', '10 minute', '10 min', '10 mins'],
    (6, 4, 'listening', 24): ['primary'],
    (6, 4, 'listening', 35): ['1,450', '1450'],
    (6, 4, 'reading', 3): ['iii'],
    (6, 4, 'reading', 5): ['i'],
    (6, 4, 'reading', 6): ['vii'],
    (6, 4, 'reading', 17): ['J'],
    (6, 4, 'reading', 30): ['vii'],
    (5, 1, 'listening', 2): ['15', '15 people'],
    (5, 1, 'reading', 7): ['pension'],
    (5, 3, 'reading', 15): ['i'],
    (5, 3, 'reading', 17): ['viii'],
    (5, 4, 'listening', 3): ['1 year', 'one year'],
    (5, 4, 'listening', 9): ['100'],
    (5, 4, 'listening', 12): ['picnic'],
    (5, 4, 'reading', 1): ['iii'],
    (5, 4, 'reading', 3): ['ii'],
    (5, 4, 'reading', 13): ['jewellery', 'jewelry'],
    (4, 2, 'reading', 2): ['economic globalisation', 'economic globalization', 'socio-economic pressures'],
    (4, 3, 'listening', 1): ['1½ years', '1.5 years', '1 1/2 years', 'one and a half years'],
    (4, 3, 'listening', 31): ['questionnaire'],
    (4, 2, 'listening', 24): ['3,000-4,000', '3000-4000', '3,000–4,000', '3000–4000', '3,000 to 4,000', '3000 to 4000'],
    (4, 3, 'listening', 37): ['facilities', 'choice of facilities', 'room for facilities'],
    (4, 3, 'reading', 15): ['i'],
    (4, 3, 'listening', 40): ['A C', 'C A'],
    (4, 4, 'listening', 4): ['10th December'],
    (4, 4, 'listening', 8): ['music', 'some music', 'music tapes', 'some music tapes', 'tapes', 'some tapes', 'photos', 'photographs'],
    (4, 4, 'listening', 9): ['music', 'some music', 'music tapes', 'some music tapes', 'tapes', 'some tapes', 'photos', 'photographs'],
    (4, 4, 'listening', 26): ['light', 'white light', 'ordinary light', 'ordinary white light'],
    (4, 4, 'reading', 20): ['D', 'E'],
    (4, 4, 'reading', 21): ['D', 'E'],
    (4, 4, 'reading', 22): ['C', 'D'],
    (4, 4, 'reading', 23): ['C', 'D'],
    (4, 4, 'reading', 29): ['i'],
    # Full comparison of all 1,600 answers with the rendered key pages, 2026-12-24.
    (4, 1, 'listening', 19): ['Café'],
    (5, 2, 'listening', 37): ['3,500'],
    (5, 4, 'listening', 2): ['between 9 and 9.30', '9-9.30', '9–9.30'],
    (6, 1, 'listening', 26): ['laptops', 'printers'],
    (6, 1, 'listening', 27): ['laptops', 'printers'],
    (6, 2, 'listening', 22): ['computer centre', 'computer center'],
    (6, 4, 'listening', 26): ['overdue books', 'overdue ones'],
    (7, 1, 'listening', 1): ['taxi', 'a taxi', 'cab', 'a cab'],
    (7, 1, 'listening', 2): ['city centre', 'city center'],
    (7, 1, 'listening', 9): ['AC 936', 'AC936'],
    (7, 2, 'reading', 22): ['food bills', 'food costs'],
    (7, 2, 'reading', 26): ['farmers consumers', 'consumers farmers'],
    (7, 3, 'listening', 7): ['B659'],
    (7, 4, 'listening', 2): ['JO6337'],
    (7, 4, 'listening', 10): ['this afternoon', 'that afternoon'],
    (7, 4, 'listening', 17): ['café'],
    (7, 4, 'listening', 37): ['5th taste', 'new taste'],
    (8, 1, 'listening', 6): ['drink', 'drinks', 'free drink', 'free drinks', 'refreshment', 'refreshments',
                             'free refreshment', 'free refreshments'],
    (8, 1, 'listening', 7): ['pianist', 'the pianist', 'a pianist', 'piano player', 'the piano player', 'a piano player'],
    (8, 2, 'reading', 7): ['tin', 'molten tin', 'metal', 'molten metal'],
    (8, 4, 'listening', 9): ['12.00', '12.00 pm', 'noon', 'mid-day', 'midday', '12', '12 pm', "12 o'clock"],
    (8, 4, 'listening', 38): ['sea level', 'sea levels', 'water level', 'water levels'],
}


def column_rows(page, left, right):
    words = sorted((w for w in page.get_text('words') if left * page.rect.width <= w[0] < right * page.rect.width),
                   key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    rows = []
    for word in words:
        middle = (word[1] + word[3]) / 2
        if rows and abs(middle - rows[-1][0]) < 3:
            rows[-1][1].append(word)
        else:
            rows.append([middle, [word]])
    return [{'text': ' '.join(w[4] for w in sorted(ws, key=lambda w: w[0])),
             'boundingBox': [min(w[1] for w in ws) / page.rect.height,
                             min(w[0] for w in ws) / page.rect.width,
                             max(w[3] for w in ws) / page.rect.height,
                             max(w[2] for w in ws) / page.rect.width]}
            for _, ws in rows]


def variants(value):
    value = re.sub(r'\(\s*or\s*\)', '', value, flags=re.I)
    if re.sub(r'\s+', '', value).upper() == 'NOTGIVEN':
        return ['NOT GIVEN']
    # Slash separators inside optional parentheses belong to that optional term.
    parts = re.split(r'\s*(?:/|\sI\s)\s*(?![^()]*\))', value)
    result = []
    for part in parts:
        values = [part.strip()]
        while any(re.search(r'\([^()]*\)', item) for item in values):
            next_values = []
            for item in values:
                match = re.search(r'\(([^()]*)\)', item)
                if not match:
                    next_values.append(item)
                    continue
                content = match[1].strip()
                next_values.append(item[:match.start()] + item[match.end():])
                for choice in content.split('/'):
                    choice = choice.strip()
                    is_suffix = choice in ('s', 'es', 'ue', 'ing', 'ling') or bool(re.match(r'\w', item[match.end():]))
                    insertion = choice if is_suffix else ' ' + choice + ' '
                    next_values.append(item[:match.start()] + insertion + item[match.end():])
            values = next_values
        for item in values:
            item = re.sub(r'\s+', ' ', item).strip(' ;')
            if re.fullmatch(r'[a-j]', item):
                item = item.upper()
            if item and item not in result:
                result.append(item)
    return result


def read_key(document, page_number):
    page = document[page_number - 1]
    all_words = page.get_text('words')
    cutoff = min((w[1] / page.rect.height for w in all_words if w[4].lower().strip('.:') == 'score'), default=.89)
    if cutoff < .45:
        cutoff = .89
    answers, groups, reviews = {}, [], []
    expected, end = None, None
    for left, right in [(0, .46), (.46, 1)]:
        rows = column_rows(page, left, right)
        numeric_positions = [r['boundingBox'][1] for r in rows
                             if r['boundingBox'][0] < cutoff and re.match(r'^[\dlI]{1,2}(?:\s|[-–—&])', r['text'])]
        number_edge = min(numeric_positions, default=left + .08) + .025
        pending = None

        def flush():
            nonlocal pending
            if not pending:
                return
            numbers, values, evidence = pending['numbers'], pending['values'], pending['rows']
            raw = '\n'.join(row['text'] for row in evidence)
            if pending['both']:
                cleaned = [v.strip() for v in values if v.strip()]
                accepted = list(dict.fromkeys(' '.join(order) for order in itertools.permutations(cleaned)))
                if len(cleaned) != 2:
                    reviews.append({'type': 'compound-answer-review', 'questions': numbers, 'raw': raw})
            elif len(numbers) > 1:
                accepted = list(dict.fromkeys(item for v in values for item in variants(v)))
                if len(values) != len(numbers):
                    reviews.append({'type': 'multi-answer-count-review', 'questions': numbers, 'raw': raw})
            else:
                accepted = variants(' '.join(values))
            if not accepted:
                reviews.append({'type': 'empty-answer', 'questions': numbers, 'raw': raw})
            box = [min(r['boundingBox'][0] for r in evidence), min(r['boundingBox'][1] for r in evidence),
                   max(r['boundingBox'][2] for r in evidence), max(r['boundingBox'][3] for r in evidence)]
            for number in numbers:
                answers[str(number)] = {'accepted': accepted or None, 'rawOcr': raw,
                    'source': {'pdfPage': page_number, 'method': 'source-text-layer', 'boundingBox': box},
                    'needsReview': [{'type': 'source-ocr-answer-review'}]}
            if len(numbers) > 1:
                groups.append(numbers)
            pending = None

        for row in rows:
            value = row['text'].strip().lstrip('·• ')
            value = re.sub(r'^I\s+0\s+', '10 ', value)
            value = re.sub(r'^IZ\s+', '12 ', value)
            if row['boundingBox'][0] >= cutoff - .005:
                break
            heading = re.search(r'Questions?\s+(\d+)\s*[-–—]\s*(\d+)', value, re.I)
            if heading:
                flush()
                expected, end = int(heading[1]), int(heading[2])
                continue
            if expected is None:
                continue
            match = re.match(r'^([\dlI]{1,2})(?:\s*[-–—&]\s*([\dlI]{1,2}))?(?:\s+(.*))?$', value)
            if match and row['boundingBox'][1] < number_edge:
                flush()
                first = int(match[1].replace('I', '1').replace('l', '1'))
                last = int(match[2].replace('I', '1').replace('l', '1')) if match[2] else first
                if first != expected:
                    reviews.append({'type': 'source-number-review', 'printedOcr': first, 'expected': expected, 'raw': value})
                    if first < expected:
                        delta = expected - first
                        first, last = expected, last + delta
                if not 1 <= first <= last <= 40:
                    reviews.append({'type': 'invalid-range', 'raw': value})
                    continue
                remainder = (match[3] or '').strip()
                is_order = bool(re.search(r'IN\s*(?:ANY|EITHER)\s*ORDER', remainder, re.I))
                both = bool(re.search(r'BOTH REQUIRED|TWO (?:WORDS|ANSWERS).*ONE MARK', remainder, re.I)) or (is_order and first == last)
                pending = {'numbers': list(range(first, last+1)), 'both': both, 'rows': [row],
                           'values': [] if is_order or not remainder else [remainder]}
                expected = last + 1
                continue
            if pending:
                if re.search(r'BOTH\s*REQUIRED|ONE\s*MARK', value, re.I):
                    pending['both'] = True
                    pending['rows'].append(row)
                elif re.search(r'IN\s*(?:ANY|EITHER)\s*ORDER', value, re.I):
                    pending['rows'].append(row)
                elif not re.match(r'^(?:Section|TEST|READING|LISTENING|PASSAGE|Each question|CORRECT SPELLING)', value, re.I):
                    pending['values'].append(value)
                    pending['rows'].append(row)
        flush()
    missing = sorted(set(range(1, 41)) - {int(n) for n in answers})
    if missing:
        reviews.append({'type': 'missing-answers', 'questions': missing})
    return {'sourcePdfPage': page_number, 'answers': answers, 'multiAnswerGroups': groups, 'needsReview': reviews}


NUMBER_WORDS = ('one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen '
                'sixteen seventeen eighteen nineteen twenty').split()
MONTHS = 'January February March April May June July August September October November December'.split()
DATE = re.compile(rf"(?:(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({'|'.join(MONTHS)})|({'|'.join(MONTHS)}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?)")
# Clock times read on the printed question page; a price such as 10.50 must not gain a colon form.
TIMES = {(5, 4, 2), (6, 2, 15), (7, 1, 7), (7, 2, 13), (7, 3, 10), (8, 1, 11), (8, 4, 9)}


def spoken_forms(item, is_time=False):
    """Ways of writing down the same heard answer: 4/four, car-park/car park, 28 June/June 28th, 1.30/1:30."""
    forms = []
    if match := re.fullmatch(r'(\d{1,2})( (?:year|month|week|day|hour|minute|time)s?)?', item):
        if 1 <= int(match[1]) <= 20: forms.append(NUMBER_WORDS[int(match[1])-1] + (match[2] or ''))
    if re.search(r'[A-Za-z]-[A-Za-z]', item): forms.append(re.sub(r'(?<=[A-Za-z])-(?=[A-Za-z])', ' ', item))
    if match := DATE.fullmatch(item):
        day, month = int(match[1] or match[4]), match[2] or match[3]
        suffix = 'th' if 10 < day < 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th')
        forms += [f'{day} {month}', f'{day}{suffix} {month}', f'{day}{suffix} of {month}', f'the {day}{suffix} of {month}',
                  f'{month} {day}', f'{month} {day}{suffix}', f'{month} the {day}{suffix}']
    if is_time: forms.append(re.sub(r'(?<=\d)\.(?=\d\d)', ':', item))
    return forms


def written_forms(accepted, both=False, listening=False, is_time=False):
    """Add notation-only equivalents; never a different word or number."""
    result = list(accepted)
    if both:
        for item in accepted:
            first, _, second = item.partition(' ')
            if second and ' ' not in second:
                result += [f'{first}, {second}', f'{first} and {second}']
    for item in result:  # also visits forms appended below, so notations combine
        for form in (re.sub(r'(?<=\d),(?=\d{3}(?!\d))', '', item), re.sub(r'\s+%', '%', item),
                     item.replace('é', 'e'), re.sub(r'^£', '', item),
                     *(spoken_forms(item, is_time) if listening else [])):
            if form not in result:
                result.append(form)
    return list(dict.fromkeys(result))


def corrected_key(document, book, test, skill):
    page_number = ANSWER_STARTS[book] + (test - 1) * 2 + (skill == 'reading')
    key = read_key(document, page_number)
    for (source_book, source_test, source_skill, question), accepted in CORRECTIONS.items():
        if (source_book, source_test, source_skill) != (book, test, skill):
            continue
        answer = key['answers'][str(question)]
        answer['accepted'] = accepted
        box = answer['source']['boundingBox']
        # A missing OCR glyph has no word rectangle. Retain a source-row region
        # covering the answer column, rather than claiming the number's tiny box
        # locates the manually read answer.
        answer['source']['boundingBox'] = [max(0, box[0]-.005), box[1], min(1, box[2]+.005), .46 if box[1] < .46 else .99]
        answer['source']['evidenceGranularity'] = 'row'
        answer['needsReview'] = [{'type': 'assistant-visual-curation', 'reviewMethod': 'assistant-visual'}]
    grouped = {number for numbers in key['multiAnswerGroups'] for number in numbers}
    for number, answer in key['answers'].items():
        both = bool(re.search(r'BOTH\s*REQUIRED|EITHER\s*ORDER', answer['rawOcr'], re.I)) and int(number) not in grouped
        if answer['accepted']:
            answer['accepted'] = written_forms(answer['accepted'], both, skill == 'listening',
                                               (book, test, int(number)) in TIMES and skill == 'listening')
    return key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--book', type=int, choices=range(4, 9), required=True)
    args = parser.parse_args()
    mapping = json.loads((ROOT / f'resources/page-maps/cambridge-{args.book:02}.json').read_text(encoding='utf-8'))
    result = {'book': args.book, 'tests': {}}
    with fitz.open(ROOT / mapping['source']['path']) as doc:
        for test in range(1, 5):
            listening_page = ANSWER_STARTS[args.book] + (test - 1) * 2
            result['tests'][str(test)] = {skill: corrected_key(doc, args.book, test, skill) for skill in ('listening', 'reading')}
    destination = ROOT / 'artifacts' / f'c{args.book}-source-answer-keys.json'
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    for test, skills in result['tests'].items():
        for skill, key in skills.items():
            print(f"C{args.book} T{test} {skill}: {len(key['answers'])}/40 answers; groups={key['multiAnswerGroups']}; reviews={key['needsReview']}")


if __name__ == '__main__':
    main()
