"""Write eye-checked transcriptions of printed listening questions into the local bank.

The transcriptions themselves live in ignored rebuild_cN_listening_templates.py files; this
module holds no paper text. It replaces presentation only (wording, blank positions, choices):
audio, transcript evidence and answers stay as they are, except accepted forms a caller lists.
"""
import argparse
import copy
import hashlib
import json
import re
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def h(text): return {'text': text, 'heading': True}
def b(text, level=0): return {'text': text, 'bullet': True, **({'level': level} if level else {})}
def layout(kind, part, title, first, last, pages, instructions, **body):
    return {'part': part, 'kind': kind, 'title': title, 'questionNumbers': list(range(first, last+1)),
            **body, 'instructions': instructions, 'pages': pages}
def diagram(part, title, pages, instructions, size, crop, fields):
    """Gaps typed on the printed picture. Boxes and crop are page-image pixels (x0, y0, x1, y1)."""
    left, top, right, bottom = crop
    return {'part': part, 'kind': 'diagram', 'title': title, 'questionNumbers': sorted(fields), 'instructions': instructions, 'pages': pages,
            'crop': [top/size[1], left/size[0], bottom/size[1], right/size[0]],
            'fields': [{'number': n, 'prompt': prompt, 'box': [round((y0-top)/(bottom-top), 5), round((x0-left)/(right-left), 5),
                        round((y1-top)/(bottom-top), 5), round((x1-left)/(right-left), 5)]} for n, ((x0, y0, x1, y1), prompt) in sorted(fields.items())]}
def write(what, limit): return [f'Complete the {what} below.', f'Write {limit} for each answer.']
def choices(*labels): return [{'value': chr(65+i), 'label': label} for i, label in enumerate(labels)]
def group(part, first, last, kind, pages, title='', instructions=None, **extra):
    return {'part': part, 'kind': kind, 'presentation': 'native', 'title': title,
            'questionNumbers': list(range(first, last+1)), 'instructions': instructions or ['Choose the correct letter, A, B or C.'],
            'pages': pages, **extra}


def texts(item):
    if item['kind'] == 'diagram': return [field['prompt'] for field in item['fields']]
    if item['kind'] in ('form', 'table', 'flow-chart'):
        def flatten(value):
            if isinstance(value, list):
                for child in value: yield from flatten(child)
            elif isinstance(value, dict): yield from flatten(value['text'])  # a cell spanning rows
            else: yield value
        return list(flatten(item['steps'] if item['kind'] == 'flow-chart' else item['rows']))
    return [line['text'] if isinstance(line, dict) else line for line in item['lines']]


def page_for(splits, test, first, n, pages):
    """`splits` gives the last question printed on the first page of a two-page group."""
    return pages[0] if len(pages) == 1 or n <= splits[test, first] else pages[1]


def preserved(data, test, accepted_changes):
    return copy.deepcopy([data.get('answerKey'), data['audio'],
      [(q['id'], q['number'], q.get('numbers'), q.get('maxChoices'), q.get('acceptedChoices'), q.get('answer'), q.get('transcriptEvidence'),
        None if (test, q['number']) in accepted_changes else q.get('accepted')) for p in data['parts'] for q in p['questions']]])


def set_question(q, prompt, meta, page, options=None):
    for field in ['prompt', 'options', 'source', 'type']:
        q.setdefault('original'+field.title(), copy.deepcopy(q.get(field)))
    q['prompt'] = prompt
    if options is not None: q['options'] = copy.deepcopy(options)
    q['source'] = {'pdfPage': page, 'method': 'assistant-visual-page', 'evidenceGranularity': 'page',
                   'boundingBox': [0, 0, 1, 1], 'confidence': None}
    q['textReview'] = meta


def prompt_for(item, line):
    def gap(match):
        parts = item.get('answerParts', {}).get(match[1])
        return f'[{match[1]}] ' + (parts['joiner'].join(['____']*parts['count']) if parts else '____')
    return re.sub(r'\{\{(\d+)\}\}', gap, line)


def crop_asset(folder, item, crops, asset_name):
    page = item['pages'][0]
    source = next(folder.glob(f'assets/listening-*-p{page}.png'))
    with Image.open(source) as image:
        top, left, bottom, right = item.pop('crop')
        cropped = image.crop((round(left*image.width), round(top*image.height), round(right*image.width), round(bottom*image.height)))
    crops[asset_name] = cropped
    return {'asset': asset_name, 'width': cropped.width, 'height': cropped.height, 'sourcePdfPage': page,
            'sourceBox': [top, left, bottom, right], 'alt': item.pop('alt', item['title'])}


def build(book, sha, date, layouts, groups, singles, multiples, answer_pages, splits, accepted_changes=None, figures=None, adverts=None, apply=False):
    """figures={(test, question): (page, (x0, y0, x1, y1), alt)} crops a picture one choice question needs, in page-image pixels.
    adverts={test: {page, ...}} names pages the PDF's distributor inserted; they hold no question and are dropped."""
    accepted_changes, figures, adverts = accepted_changes or {}, figures or {}, adverts or {}
    def review(pages): return {'method': 'assistant-visual-page', 'date': date, 'sourcePdfPages': pages, 'sourceSha256': sha}
    def finish(item): item['review'] = review(item.pop('pages')); return item
    total = [0, 0]
    for test in range(1, 5):
        folder = ROOT/f'resources/cambridge/c{book}/test-{test}'
        path = folder/'listening.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        assert data['sources']['paper']['sha256'] == sha
        if test == 1: assert hashlib.sha256((ROOT/data['sources']['paper']['path']).read_bytes()).hexdigest() == sha
        before = preserved(data, test, accepted_changes)
        questions = {q['number']: q for p in data['parts'] for q in p['questions']}
        assert sorted(questions) == list(range(1, 41))
        inline, native, crops, items = [], [], {}, copy.deepcopy(layouts[test])
        for item in items:
            fields, pages = texts(item), item['pages']
            nums = [int(n) for line in fields for n in re.findall(r'\{\{(\d+)\}\}', line)]
            assert sorted(nums) == item['questionNumbers'], (test, nums)
            if item['kind'] == 'diagram': item['asset'] = crop_asset(folder, item, crops, f'./assets/listening-diagram-{nums[0]}.png')
            for n in nums:
                # Gaps answered in either order share one question and show each other's wording.
                shared = questions[n]['numbers'] if questions[n]['type'] == 'multiple-text' else [n]
                assert questions[n]['type'] in ('text', 'multiple-text') and set(shared) <= set(nums), (test, n)
                line = ' / '.join(line for line in fields if any('{{'+str(m)+'}}' in line for m in shared))
                set_question(questions[n], prompt_for(item, line), review(pages), page_for(splits, test, nums[0], n, pages))
            finish(item)
            inline += nums
        for (t, n), accepted in accepted_changes.items():
            if t != test: continue
            questions[n].setdefault('originalAccepted', questions[n]['accepted'])
            questions[n]['accepted'] = accepted
        for part in data['parts']:
            part['questionGroups'] = []
            for original in groups[test]:
                if original['part'] != part['number']: continue
                g = copy.deepcopy(original)
                labels, first, pages = g.pop('labels', None), g['questionNumbers'][0], g['pages']
                if 'crop' in g: g['asset'] = crop_asset(folder, g, crops, f'./assets/listening-inline-map-{first}.png')
                for n in g['questionNumbers']:
                    q = questions[n]
                    if g['kind'] == 'single': prompt, opts = singles[test][n]; opts = choices(*opts)
                    elif g['kind'] == 'multiple': prompt, opts = multiples[test, first]; opts = choices(*opts)
                    else: prompt, opts = labels[n-first], g['options']
                    assert set(q['accepted']) <= {o['value'] for o in opts}, (test, n)
                    expected = 'matching' if g['kind'] == 'map' else g['kind']
                    # Older imports could not tell a lettered matching item from a gap or a choice.
                    assert q['type'] == expected or (expected == 'matching' and q['type'] in ('single', 'text')), (test, n, q['type'])
                    if expected == 'multiple':
                        assert q['numbers'] == g['questionNumbers'] and q['maxChoices'] == len(q['numbers']), (test, n)
                    set_question(q, prompt, review(pages), page_for(splits, test, first, n, pages), opts)
                    q['type'] = expected
                    if (test, n) in figures:
                        page, (x0, y0, x1, y1), alt = figures[test, n]
                        with Image.open(next(folder.glob(f'assets/listening-*-p{page}.png'))) as image: width, height = image.size
                        q['figure'] = crop_asset(folder, {'pages': [page], 'crop': [y0/height, x0/width, y1/height, x1/width], 'alt': alt, 'title': ''},
                                                 crops, f'./assets/listening-figure-{n}.png')
                native += g['questionNumbers']
                part['questionGroups'].append(finish(g))
            if dropped := [a for a in part.get('assets') or [] if a['sourcePdfPage'] in adverts.get(test, ())]:
                part['removedAdvertAssets'] = dropped
                part['assets'] = [a for a in part['assets'] if a not in dropped]
            for asset in part.get('assets') or []:
                asset['questionNumbers'] = [q['number'] for q in part['questions'] if q['source']['pdfPage'] == asset['sourcePdfPage']]
                assert asset['questionNumbers'], (test, asset['asset'])
                asset['alt'] = f'Questions {min(asset["questionNumbers"])}–{max(asset["questionNumbers"])} · 原卷题面'
        assert sorted(native+inline) == list(range(1, 41)), (test, sorted(native+inline))
        assert sorted(inline) == sorted(n for n, q in questions.items() if q['type'] in ('text', 'multiple-text'))
        assert preserved(data, test, accepted_changes) == before, 'Answer/audio/evidence mutation'
        # The page-image presentation is no longer needed once every question is transcribed.
        if data.get('sourceDisplay') == 'image': data['originalSourceDisplay'] = data.pop('sourceDisplay')
        data['verified'] = False
        data['status'] = 'needs-review'
        data['questionPresentationReview'] = {**review(sorted({q['source']['pdfPage'] for q in questions.values()})),
          'inlineScoringPoints': len(inline), 'nativeScoringPoints': len(native),
          'scope': 'Visual transcription of question presentation; audio mappings and transcript evidence preserved. Not official certification.'}
        changed = [n for t, n in accepted_changes if t == test]
        data['answerKeyVisualReview'] = {**review([answer_pages[test]]), 'scoringPoints': 40,
          'result': 'Compared with the printed listening key.' + (f' Accepted forms changed for the two-gap question {changed}.' if changed else ' No accepted answer changed.')}
        document = {'schemaVersion': 1, 'book': book, 'test': test, 'skill': 'listening', 'source': data['sources']['paper'], 'layouts': items}
        if apply:
            backup = ROOT/f'.cache/backups/c{book}-listening-templates/test-{test}'
            backup.mkdir(parents=True, exist_ok=True)
            if not (backup/'listening.json').exists(): shutil.copy2(path, backup/'listening.json')
            for name, image in crops.items(): image.save(folder/name)
            pictures = [o['asset'] for o in [*items, *[g for part in data['parts'] for g in part['questionGroups']]] if 'asset' in o]
            for picture in [*pictures, *[q['figure'] for q in questions.values() if 'figure' in q]]:
                picture['sha256'] = hashlib.sha256((folder/picture['asset']).read_bytes()).hexdigest()
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
            (folder/'listening-layouts.json').write_text(json.dumps(document, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        total[0] += len(inline); total[1] += len(native)
        print(f'C{book} T{test}: {len(items)} layouts / {len(inline)} inline / {len(groups[test])} native groups / {len(native)} native')
    print('total', total, 'applied' if apply else 'check only')


def run(**arguments):
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    build(**arguments, apply=parser.parse_args().apply)
