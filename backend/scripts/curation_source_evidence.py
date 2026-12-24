"""Bind manual curations to actual source text and page-level evidence.

Page evidence is deliberately coarse. It must never be presented as a detected
question-specific OCR rectangle or a fabricated quotation of the raw OCR.
"""
import hashlib
import json
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[2]


def bind_source_evidence(records, book, test):
    mapping = json.loads((ROOT / f'resources/page-maps/cambridge-{book:02}.json').read_text(encoding='utf-8'))
    paper = mapping['source']
    cache = ROOT / '.cache/cambridge-importer' / paper['fingerprint']
    lookups = {}
    for folder in ('questions', 'answers'):
        path = cache / folder / f'test-{test}-listening.json'
        if path.exists():
            data = json.loads(path.read_text(encoding='utf-8'))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            for page in data.get('pages', []):
                lookups[(folder, page['pdfPage'])] = (page, path, digest)
    with fitz.open(ROOT / paper['path']) as document:
        for record in records:
            page_number = record['sourcePdfPage']
            folder = 'questions' if record['target'] == 'prompt' else 'answers'
            evidence = lookups.get((folder, page_number))
            if evidence is None:
                matches = sorted(cache.glob(f'skills-*/page-{page_number:04}.json'))
                if matches:
                    path = matches[-1]
                    data = json.loads(path.read_text(encoding='utf-8'))
                    if data.get('sourcePdfSha256') == paper['sha256']:
                        evidence = (data, path, hashlib.sha256(path.read_bytes()).hexdigest())
            record['evidenceGranularity'] = 'page'
            record['evidenceBoundingBox'] = [0.0, 0.0, 1.0, 1.0]
            record['ocrFileSha256'] = None
            if evidence:
                page, path, digest = evidence
                record['originalOcr'] = '\n'.join(line['text'] for line in page.get('lines', []))
                record['ocrFileSha256'] = digest
                record['evidenceCachePath'] = path.relative_to(ROOT).as_posix()
                record['evidenceMethod'] = page.get('method', 'ocr')
            else:
                record['originalOcr'] = document[page_number-1].get_text(sort=True).strip()
                record['evidenceMethod'] = 'source-text-layer' if record['originalOcr'] else 'assistant-visual-page'


def refresh_reading_evidence(book, test):
    """Update provenance only; preserve the reviewed article and question text."""
    output = ROOT / f'resources/cambridge/c{book}/test-{test}'
    curation_path = output / 'curations.json'
    records = json.loads(curation_path.read_text(encoding='utf-8'))['curations']
    records = {str(r['question']): r for r in records if r['skill'] == 'reading' and r['target'] == 'answer'}
    path = output / 'reading.json'
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding='utf-8'))
    for number, answer in data.get('answerKey', {}).items():
        record = records.get(number)
        if record:
            answer['rawOcr'] = record['originalOcr']
            answer['source'] = {'pdfPage': record['sourcePdfPage'], 'method': 'assistant-visual-page',
                                'boundingBox': record['evidenceBoundingBox'], 'confidence': None,
                                'evidenceGranularity': 'page', 'ocrFileSha256': record['ocrFileSha256']}
    for passage in data.get('passages', []):
        for group in passage.get('groups', []):
            for question in group.get('questions', []):
                answer = data['answerKey'].get(str(question['number']))
                if answer:
                    question['answer'] = answer
    data['sources']['curationEvidence'] = {'path': curation_path.relative_to(ROOT).as_posix(),
        'sha256': hashlib.sha256(curation_path.read_bytes()).hexdigest(), 'granularity': 'page'}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    for book in (9, 10, 11):
        for test in range(1, 5):
            refresh_reading_evidence(book, test)
