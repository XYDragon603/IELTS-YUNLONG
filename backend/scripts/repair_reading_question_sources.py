"""Keep complete source pages visible when C10/11 question text is incomplete.

This is an image fallback, not an interactive-template conversion or a claim
that damaged OCR has been transcribed. Answer keys and review status are kept.
"""
import json
from pathlib import Path

import fitz
from skill_parsers import crop

ROOT = Path(__file__).resolve().parents[2]


def repair(book):
    for test in range(1, 5):
        folder = ROOT / f'resources/cambridge/c{book}/test-{test}'
        file = folder / 'reading.json'
        data = json.loads(file.read_text(encoding='utf-8'))
        excluded_pages = set(data.get('excludedPdfPages', []))
        page_map = json.loads((ROOT / f'resources/page-maps/cambridge-{book:02d}.json').read_text(encoding='utf-8'))
        reading_end = page_map['tests'][str(test)]['reading']['pdfEndPage']
        groups = [g for p in data['passages'] for g in p['groups']]
        article_pages = {n for p in data['passages'] for block in p.get('blocks', [])
                         for n in (block.get('source', {}).get('pdfPages') or
                                   [block.get('source', {}).get('pdfPage')]) if n}
        with fitz.open(ROOT / data['sources']['paper']['path']) as document:
            rendered = {}
            for passage_index, passage in enumerate(data['passages']):
                later_passages = data['passages'][passage_index + 1:]
                next_passage_pages = [n for p in later_passages for block in p.get('blocks', [])
                                      for n in (block.get('source', {}).get('pdfPages') or
                                                [block.get('source', {}).get('pdfPage')]) if n]
                next_passage_pages += [g['source']['pdfPage'] for p in later_passages for g in p['groups']]
                passage_end = min(next_passage_pages, default=reading_end + 1)
                for group in passage['groups']:
                    sources = [group.get('source', {})]
                    sources += [q.get('source', {}) for q in group['questions']]
                    sources += [o.get('source', {}) for o in group.get('options', [])]
                    for q in group['questions']:
                        sources += [o.get('source', {}) for o in q.get('options', [])]
                    pages = {s['pdfPage'] for s in sources if s.get('pdfPage')}
                    assets = group.get('assets') or ([group['asset']] if group.get('asset') else [])
                    pages.update(a['sourcePdfPage'] for a in assets if a.get('sourcePdfPage'))
                    if not pages:
                        raise ValueError(f'C{book} T{test}: group has no question source page')
                    start = group['source']['pdfPage']
                    following = groups[groups.index(group) + 1:]
                    end = next((g['source']['pdfPage'] for g in following
                                if g['source']['pdfPage'] > start), reading_end + 1)
                    end = min(end, passage_end)
                    # Some continuations have no OCR question numbers. Known
                    # excluded pages (e.g. inserted advertisements) are never sources.
                    pages = {n for n in pages if n < passage_end and n not in excluded_pages}
                    pages.update(n for n in range(start, end)
                                 if n not in article_pages and n not in excluded_pages)
                    context = group.get('context', '').lower()
                    if 'correct ending' in context:
                        group['type'] = 'matching-sentence-endings'
                    elif context.startswith('answer the questions'):
                        group['type'] = 'short-answer'
                    elif context.startswith('label the diagram'):
                        group['type'] = 'diagram-label-completion'
                    for page in sorted(pages):
                        if page not in rendered:
                            rendered[page] = crop(document, page, [.025, .02, .98, .98], folder,
                                                  f'reading-question-source-p{page}.png')
                    group['assets'] = [rendered[page] for page in sorted(pages)]
                    group.pop('asset', None)
            note = {'type': 'interactive-template-pending',
                    'message': 'Original question pages are visible; incomplete OCR prompts and inline completion layouts still require source transcription.'}
            data['needsReview'] = [item for item in data.get('needsReview', [])
                                   if item.get('type') != note['type']] + [note]
            data['verified'] = False
            data['status'] = 'needs-review'
        file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f'C{book} T{test}: {len(rendered)} full original question pages attached')


def repair_known_asset_records():
    # Regenerate from recorded PDF coordinates; never merely bless a changed hash.
    for test, numbers in ((3, [18, 23]), (3, [32, 36]), (4, [14, 17])):
        folder = ROOT / f'resources/cambridge/c13/test-{test}'
        file = folder / 'reading.json'
        data = json.loads(file.read_text(encoding='utf-8'))
        group = next(g for p in data['passages'] for g in p['groups'] if g['questionRange'] == numbers)
        asset = group['asset']
        with fitz.open(ROOT / data['sources']['paper']['path']) as document:
            group['asset'] = crop(document, asset['sourcePdfPage'], asset['boundingBox'], folder,
                                  Path(asset['asset']).name)
        file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f'C13 T{test} Q{numbers}: source image and metadata regenerated')


if __name__ == '__main__':
    for book in (10, 11):
        repair(book)
    repair_known_asset_records()
