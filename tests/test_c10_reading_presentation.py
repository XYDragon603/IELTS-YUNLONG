"""Presentation checks against source-reviewed C10 resources, not key certification."""
import json
import hashlib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'resources/cambridge'


class C10ReadingPresentationTest(unittest.TestCase):
    def test_reviewed_passages_have_source_paragraphs_subtitles_and_two_footnotes(self):
        expected = {1: [12, 9, 11], 2: [7, 6, 11], 3: [5, 9, 11], 4: [10, 11, 10]}
        total = subtitles = footnotes = 0
        for test, counts in expected.items():
            paper = json.loads((ROOT / f'c10/test-{test}/reading.json').read_text(encoding='utf-8'))
            self.assertEqual([len(p['blocks']) for p in paper['passages']], counts)
            for passage in paper['passages']:
                self.assertTrue(passage['beforeFullTextReviewBlocks'])
                self.assertTrue(passage['beforeFullTextReviewTitle'])
                text = '\n\n'.join(b['text'] for b in passage['blocks'])
                self.assertEqual(passage['textReview']['bodySha256'], hashlib.sha256(text.encode('utf-8')).hexdigest())
                self.assertEqual(passage['textReview']['sourceSha256'], paper['sources']['paper']['sha256'])
                self.assertEqual(passage['textReview']['sourcePdfPages'], sorted({n for b in passage['blocks'] for n in b['source']['pdfPages']}))
                self.assertNotRegex(text, r'[\ufffd\x00-\x08ω]')
                for block in passage['blocks']:
                    self.assertNotIn('\n', block['text'])
                    self.assertEqual(block['source']['evidenceGranularity'], 'page')
                    self.assertIsNone(block['source']['confidence'])
                total += len(passage['blocks'])
                subtitles += bool(passage.get('subtitle'))
                footnotes += len(passage.get('footnotes', []))
                self.assertNotIn('READING PASSAGE', text)
                self.assertNotIn('Questions ', text)
            self.assertFalse(paper['verified'])
        self.assertEqual((total, subtitles, footnotes), (112, 10, 2))

    def test_lettered_sections_preserve_continuation_paragraphs(self):
        stepwells = json.loads((ROOT / 'c10/test-1/reading.json').read_text(encoding='utf-8'))['passages'][0]
        self.assertIn('One of the larger examples', stepwells['blocks'][8]['text'])
        self.assertTrue(stepwells['blocks'][8]['text'].startswith('Rajasthan also'))
        evidence = stepwells['textReview']['boundaryCrossCheck']
        self.assertEqual(evidence['pdfPage'], 13)
        self.assertEqual(hashlib.sha256((ROOT.parents[1] / evidence['path']).read_bytes()).hexdigest(), evidence['sha256'])
        paper = json.loads((ROOT / 'c10/test-4/reading.json').read_text(encoding='utf-8'))
        blocks = paper['passages'][1]['blocks']
        self.assertEqual([b['section'] for b in blocks], list('AABCDEFGGHH'))
        self.assertEqual([i for i, b in enumerate(blocks) if b.get('sectionContinuation')], [1, 8, 10])
        self.assertTrue(all(not blocks[i]['text'].startswith(blocks[i]['section'] + ' ') for i in [1, 8, 10]))
        # The source's unindented “In 1994” sentence continues the same paragraph
        # across the page break; it is not an extra independent paragraph.
        evolution = paper['passages'][2]['blocks'][4]
        self.assertIn('In 1994', evolution['text'])
        self.assertEqual(evolution['source']['pdfPages'], [92, 93])

    def test_all_questions_are_independent_and_all_completion_groups_are_inline(self):
        layouts_total = inline_total = questions_total = 0
        for test in range(1, 5):
            folder = ROOT / f'c10/test-{test}'
            paper = json.loads((folder / 'reading.json').read_text(encoding='utf-8'))
            layouts = json.loads((folder / 'reading-layouts.json').read_text(encoding='utf-8'))
            self.assertEqual(layouts['source']['sha256'], paper['sources']['paper']['sha256'])
            by_numbers = {tuple(l['questionNumbers']): l for l in layouts['layouts']}
            questions = []
            for passage in paper['passages']:
                for group in passage['groups']:
                    numbers = tuple(q['number'] for q in group['questions'])
                    inline = by_numbers.get(numbers)
                    self.assertTrue(group.get('instructions'))
                    for q in group['questions']:
                        questions.append(q)
                        self.assertTrue(q['prompt'])
                        self.assertNotIn('请对照', q['prompt'])
                        self.assertNotIn('Questions ', q['prompt'])
                        self.assertEqual(q['answer']['accepted'], paper['answerKey'][str(q['number'])]['accepted'])
                        options = q.get('options') or group.get('options')
                        if options:
                            values = {o['value'] for o in options}
                            self.assertTrue(set(q['answer']['accepted']) <= values)
                            self.assertTrue(all('请对照' not in o['label'] for o in options))
                    if inline:
                        def strings(value):
                            if isinstance(value, str): return [value]
                            if isinstance(value, list): return [s for v in value for s in strings(v)]
                            return strings(value.get('text', ''))
                        text = '\n'.join(strings(inline.get('rows', inline.get('lines'))))
                        self.assertEqual(sorted(map(int, re.findall(r'\{\{(\d+)\}\}', text))), list(numbers))
                        inline_total += len(numbers)
                    else:
                        self.assertEqual(group['presentation'], 'native')
            self.assertEqual(sorted(q['number'] for q in questions), list(range(1, 41)))
            self.assertFalse(paper['verified'])
            self.assertFalse(paper['questionPresentationReview']['passageProofreadingPending'])
            layouts_total += len(by_numbers)
            questions_total += len(questions)
        self.assertEqual((questions_total, layouts_total, inline_total), (160, 8, 37))

    def test_heading_examples_do_not_shift_the_question_paragraphs(self):
        for test, first, expected in [(1, 14, 'ABCDEGHI'), (2, 1, 'ABCDEFG'), (3, 1, 'BCDE')]:
            paper = json.loads((ROOT / f'c10/test-{test}/reading.json').read_text(encoding='utf-8'))
            group = next(g for p in paper['passages'] for g in p['groups'] if g['questionRange'][0] == first)
            self.assertEqual([q['prompt'] for q in group['questions']], [f'Paragraph {c}' for c in expected])

    def test_two_printed_spaces_are_one_question_and_one_key(self):
        folder = ROOT / 'c10/test-2'
        paper = json.loads((folder / 'reading.json').read_text(encoding='utf-8'))
        layout = json.loads((folder / 'reading-layouts.json').read_text(encoding='utf-8'))['layouts'][0]
        self.assertEqual(layout['answerParts'], {'23': {'count': 2, 'joiner': ' and '}})
        self.assertEqual(layout['questionNumbers'].count(23), 1)
        q = next(q for p in paper['passages'] for g in p['groups'] for q in g['questions'] if q['number'] == 23)
        self.assertEqual(q['prompt'].count('____'), 2)
        self.assertEqual(len(paper['answerKey']), 40)

    def test_excluded_pages_are_never_question_assets_in_any_book(self):
        for file in ROOT.glob('c*/test-*/reading.json'):
            paper = json.loads(file.read_text(encoding='utf-8'))
            excluded = set(paper.get('excludedPdfPages', []))
            for passage in paper['passages']:
                for group in passage['groups']:
                    for asset in group.get('assets', []):
                        self.assertNotIn(asset.get('sourcePdfPage'), excluded, str(file))
            if paper['book'] == 10:
                question_pages = {g['source']['pdfPage'] for p in paper['passages'] for g in p['groups']}
                for passage in paper['passages']:
                    self.assertTrue(passage['blocks'])
                    self.assertTrue(all(b['source']['pdfPage'] not in question_pages for b in passage['blocks']))


if __name__ == '__main__':
    unittest.main()
