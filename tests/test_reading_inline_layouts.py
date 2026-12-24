"""Structural regression checks for Cambridge 13–20 inline reading groups."""

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / 'resources' / 'cambridge'
COMPLETION = {'notes-completion', 'summary-completion', 'table-completion',
              'sentence-completion', 'flow-chart-completion'}


class ReadingInlineLayoutsTest(unittest.TestCase):
    @staticmethod
    def layout_text(layout):
        def flatten(value):
            if isinstance(value, str):
                return [value]
            if isinstance(value, list):
                return [text for item in value for text in flatten(item)]
            return [value['text']] if isinstance(value, dict) and 'text' in value else []
        if layout['kind'] == 'diagram':
            return '\n'.join(field['prompt'] for field in layout['fields'])
        fields = ['columns', 'rows'] if layout['kind'] == 'table' else ['steps'] if layout['kind'] == 'flow-chart' else ['rows'] if layout['kind'] == 'form' else ['lines']
        return '\n'.join(text for field in fields for text in flatten(layout.get(field, [])))

    def test_every_completion_group_has_one_numbered_inline_blank(self):
        for book in range(13, 21):
            for test in range(1, 5):
                folder = ROOT / f'c{book}' / f'test-{test}'
                reading = json.loads((folder / 'reading.json').read_text(encoding='utf-8'))
                layouts_path = folder / 'reading-layouts.json'
                layouts = json.loads(layouts_path.read_text(encoding='utf-8'))
                self.assertEqual(layouts['source']['sha256'], reading['sources']['paper']['sha256'])
                groups = {tuple(q['number'] for q in group['questions']): group
                          for passage in reading['passages'] for group in passage['groups']}
                seen = set()
                for layout in layouts['layouts']:
                    numbers = tuple(layout['questionNumbers'])
                    with self.subTest(book=book, test=test, numbers=numbers):
                        self.assertNotIn(numbers, seen)
                        self.assertIn(numbers, groups)
                        text = self.layout_text(layout)
                        tokens = [int(n) for n in re.findall(r'\{\{(\d+)\}\}', text)]
                        self.assertEqual(sorted(tokens), sorted(numbers))
                        self.assertNotRegex(text, r'[\ufffd\x07]')
                        self.assertEqual(layout['review']['method'], 'assistant-visual')
                        if 'options' in layout:
                            self.assertEqual(len({o['value'] for o in layout['options']}),
                                             len(layout['options']))
                    seen.add(numbers)
                for numbers, group in groups.items():
                    with self.subTest(book=book, test=test, classified=numbers):
                        self.assertNotEqual(group['type'], 'unclassified')
                    if group['type'] in COMPLETION:
                        with self.subTest(book=book, test=test, completion=numbers):
                            self.assertIn(numbers, seen)
                    if group['type'] in {'matching-information', 'matching-features',
                                         'matching-sentence-endings'}:
                        with self.subTest(book=book, test=test, choices=numbers):
                            self.assertTrue(group.get('options') or all(
                                question.get('options') for question in group['questions']))
                    if group['type'] == 'matching-headings':
                        with self.subTest(book=book, test=test, headings=numbers):
                            self.assertGreaterEqual(len(group.get('options', [])), len(numbers))
                            self.assertEqual([q['prompt'] for q in group['questions']], [
                                f'{"Section" if "sections" in group["context"] else "Paragraph"} '
                                f'{chr(ord("A") + index)}'
                                for index in range(len(numbers))])

    def test_corrected_multi_select_is_not_a_sentence_completion(self):
        reading = json.loads((ROOT / 'c20' / 'test-3' / 'reading.json').read_text(encoding='utf-8'))
        group = next(group for passage in reading['passages'] for group in passage['groups']
                     if group['questionRange'] == [22, 23])
        self.assertEqual(group['type'], 'multiple-choice')
        self.assertEqual([o['value'] for o in group['options']], list('ABCDE'))

    def test_c11_completion_templates_match_the_source_paper_and_question_controls(self):
        from PIL import Image
        total = 0
        kinds = []
        for test in range(1, 5):
            folder = ROOT / 'c11' / f'test-{test}'
            reading = json.loads((folder / 'reading.json').read_text(encoding='utf-8'))
            document = json.loads((folder / 'reading-layouts.json').read_text(encoding='utf-8'))
            self.assertFalse(reading['verified'])
            self.assertEqual(reading['status'], 'needs-review')
            self.assertEqual(document['source']['sha256'], reading['sources']['paper']['sha256'])
            groups = {tuple(q['number'] for q in g['questions']): g for p in reading['passages'] for g in p['groups']}
            self.assertTrue(all(q.get('prompt') for g in groups.values() for q in g['questions']))
            for layout in document['layouts']:
                numbers = layout['questionNumbers']
                group = groups[tuple(numbers)]
                blanks = [int(n) for n in re.findall(r'\{\{(\d+)\}\}', self.layout_text(layout))]
                self.assertEqual(sorted(blanks), sorted(numbers))
                self.assertTrue(layout['instructions'])
                kinds.append(layout['kind'])
                for q in group['questions']:
                    self.assertTrue(q['prompt'])
                    options = q.get('options') or group.get('options') or []
                    if options:
                        self.assertTrue(set(q['answer']['accepted']).issubset({o['value'] for o in options}))
                if layout['kind'] == 'diagram':
                    asset = layout['asset']
                    with Image.open(folder / asset['asset']) as img:
                        self.assertEqual(img.size, (asset['width'], asset['height']))
                    for field in layout['fields']:
                        top, left, bottom, right = field['box']
                        self.assertTrue(0 <= top < bottom <= 1 and 0 <= left < right <= 1)
                total += len(numbers)
        self.assertEqual(total, 60)
        self.assertEqual(len(kinds), 11)
        self.assertEqual(kinds.count('diagram'), 2)

    def test_bentham_summary_keeps_five_blanks_and_word_bank(self):
        folder = ROOT / 'c13' / 'test-4'
        reading = json.loads((folder / 'reading.json').read_text(encoding='utf-8'))
        layouts = json.loads((folder / 'reading-layouts.json').read_text(encoding='utf-8'))['layouts']
        group = next(group for passage in reading['passages'] for group in passage['groups']
                     if group['questionRange'] == [30, 34])
        layout = next(layout for layout in layouts if layout['questionNumbers'] == list(range(30, 35)))
        self.assertEqual(group['type'], 'summary-completion')
        self.assertEqual([o['value'] for o in group['options']], list('ABCDEFG'))
        self.assertEqual(sorted(int(n) for n in re.findall(r'\{\{(\d+)\}\}',
                                                    self.layout_text(layout))), list(range(30, 35)))

    def test_c11_native_prompts_choices_and_original_section_labels(self):
        count = 0
        sections = {(1, 3): 'ABCDEFGH', (2, 2): 'ABCDEFG', (3, 3): 'ABCDEFG', (4, 3): 'ABCDEF'}
        for test in range(1, 5):
            data = json.loads((ROOT / 'c11' / f'test-{test}' / 'reading.json').read_text(encoding='utf-8'))
            for passage in data['passages']:
                expected = sections.get((test, passage['number']))
                if expected:
                    self.assertEqual(''.join(block['section'] for block in passage['blocks']), expected)
                    self.assertTrue(all(block['text'].startswith(block['section'] + ' ') for block in passage['blocks']))
                for group in passage['groups']:
                    if group.get('presentation') != 'native':
                        continue
                    self.assertTrue(group['instructions'])
                    for q in group['questions']:
                        self.assertEqual(q['textReview']['method'], 'assistant-visual')
                        self.assertNotRegex(q['prompt'], r'(?i)(write the correct|on your answer sheet|in boxes)')
                        self.assertLess(len(q['prompt']), 300)
                        choices = q.get('options') or group.get('options')
                        if choices:
                            self.assertTrue(set(q['answer']['accepted']).issubset({o['value'] for o in choices}))
                            self.assertFalse(any('请对照' in o['label'] for o in choices))
                        count += 1
        self.assertEqual(count, 100)

    def test_c11_listening_templates_cover_every_text_question_once(self):
        total = 0
        for test in range(1, 5):
            folder = ROOT / 'c11' / f'test-{test}'
            data = json.loads((folder / 'listening.json').read_text(encoding='utf-8'))
            document = json.loads((folder / 'listening-layouts.json').read_text(encoding='utf-8'))
            self.assertFalse(data['verified'])
            self.assertEqual(document['source']['sha256'], data['sources']['paper']['sha256'])
            for part in data['parts']:
                expected = [q['number'] for q in part['questions'] if q['type'] == 'text']
                actual = []
                for layout in document['layouts']:
                    if layout['part'] != part['number']:
                        continue
                    blanks = [int(n) for n in re.findall(r'\{\{(\d+)\}\}', self.layout_text(layout))]
                    self.assertEqual(sorted(blanks), layout['questionNumbers'])
                    self.assertRegex(layout['instructions'][-1], r'^Write ONE WORD')
                    actual.extend(blanks)
                self.assertEqual(sorted(actual), sorted(expected))
                self.assertEqual(len(actual), len(set(actual)))
                total += len(actual)
        self.assertEqual(total, 81)

    def test_c11_full_passages_preserve_source_boundaries_subtitles_and_review_trace(self):
        import hashlib
        counts = {1: [7, 7, 8], 2: [6, 7, 9], 3: [5, 8, 7], 4: [12, 9, 6]}
        subtitles = 0
        bad_text = ['—:', 'unless j cheap', 'future ; aspiration', 'rotating < piece',
                    'In asimilar', 'abstract anc', 'the branche of', 'set of scientifi laws',
                    'symbolizing asegment', 'audience ina moment', 'p,f-b,v', 'town-dweller:']
        for test in range(1, 5):
            data = json.loads((ROOT / 'c11' / f'test-{test}' / 'reading.json').read_text(encoding='utf-8'))
            for passage, count in zip(data['passages'], counts[test]):
                self.assertEqual(len(passage['blocks']), count)
                self.assertTrue(passage['originalOcrBlocks'])
                self.assertTrue(passage['beforeFullTextReviewBlocks'])
                text = '\n\n'.join(b['text'] for b in passage['blocks'])
                for fragment in bad_text:
                    self.assertNotIn(fragment, text)
                review = passage['textReview']
                self.assertEqual(review['bodySha256'], hashlib.sha256(text.encode('utf-8')).hexdigest())
                self.assertEqual(review['sourceSha256'], data['sources']['paper']['sha256'])
                self.assertEqual(review['sourcePdfPages'], sorted({n for b in passage['blocks'] for n in b['source']['pdfPages']}))
                for block in passage['blocks']:
                    self.assertEqual(block['source']['evidenceGranularity'], 'page')
                    if 'section' not in block:
                        self.assertNotIn('\n\n', block['text'])
                subtitles += bool(passage.get('subtitle'))
        self.assertEqual(subtitles, 4)
        language = json.loads((ROOT / 'c11' / 'test-4' / 'reading.json').read_text(encoding='utf-8'))['passages'][2]
        text = '\n\n'.join(b['text'] for b in language['blocks'])
        self.assertIn('şehirliliştiremediklerimizdensiniz', text)
        self.assertIn('munintuma’a', text)

    def test_c11_t4_conflicting_key_is_corrected_from_the_explanation_with_a_trace(self):
        import hashlib
        data = json.loads((ROOT / 'c11' / 'test-4' / 'reading.json').read_text(encoding='utf-8'))
        questions = {q['number']: q for p in data['passages'] for g in p['groups'] for q in g['questions']}
        values = ['TRUE', 'TRUE', 'NOT GIVEN', 'TRUE', 'FALSE', 'C', 'A', 'E']
        for number, value in zip(range(19, 27), values):
            answer = questions[number]['answer']
            self.assertEqual(answer['accepted'], [value])
            self.assertEqual(data['answerKey'][str(number)]['accepted'], [value])
            correction = answer['referenceCorrection']
            self.assertEqual(correction['originalPdfPage'], 132)
            self.assertEqual(correction['status'], 'provisional')
            self.assertIn(correction['pdfPage'], [154, 155, 156])
        reference = ROOT.parents[1] / questions[19]['answer']['referenceCorrection']['path']
        self.assertEqual(hashlib.sha256(reference.read_bytes()).hexdigest(), questions[19]['answer']['referenceCorrection']['sha256'])

    def test_c11_listening_choices_have_complete_groups_and_source_map_ranges(self):
        from PIL import Image
        points, groups_count, pairs = 0, 0, 0
        for test in range(1, 5):
            folder = ROOT / 'c11' / f'test-{test}'
            data = json.loads((folder / 'listening.json').read_text(encoding='utf-8'))
            for part in data['parts']:
                numbers = []
                for group in part['questionGroups']:
                    groups_count += 1
                    numbers.extend(group['questionNumbers'])
                    self.assertEqual(group['presentation'], 'native')
                    self.assertTrue(group['instructions'])
                    if group['kind'] == 'map':
                        letters = {1: 'ABCDEFGHI', 2: 'ABCDEFG', 4: 'ABCDEFGH'}[test]
                        self.assertEqual(''.join(o['value'] for o in group['options']), letters)
                        with Image.open(folder / group['asset']['asset']) as img:
                            self.assertEqual(img.size, (group['asset']['width'], group['asset']['height']))
                    if group['kind'] == 'multiple':
                        pairs += 1
                        self.assertEqual(len(group['questionNumbers']), 2)
                    for n in group['questionNumbers']:
                        q = next(q for q in part['questions'] if q['number'] == n)
                        self.assertNotIn(' — A ', q['prompt'])
                        self.assertEqual(q['textReview']['method'], 'assistant-visual')
                        self.assertIn(q['source']['pdfPage'], group['review']['sourcePdfPages'])
                        self.assertTrue(set(q['accepted']).issubset({o['value'] for o in q['options']}))
                        if group['kind'] == 'multiple':
                            self.assertEqual(q['maxChoices'], 2)
                            self.assertEqual(q['numbers'], group['questionNumbers'])
                        elif group['kind'] == 'single':
                            self.assertEqual(len(q['options']), 3)
                        elif group['kind'] == 'matching':
                            self.assertEqual(q['type'], 'matching')
                            self.assertEqual(q['options'], group['options'])
                self.assertEqual(sorted(numbers), [q['number'] for q in part['questions'] if q['type'] != 'text'])
                self.assertEqual(len(numbers), len(set(numbers)))
                points += len(numbers)
        self.assertEqual((points, groups_count, pairs), (79, 20, 8))

    def test_two_letter_questions_keep_complete_shared_prompt(self):
        reading = json.loads((ROOT / 'c20' / 'test-2' / 'reading.json').read_text(encoding='utf-8'))
        group = next(group for passage in reading['passages'] for group in passage['groups']
                     if group['questionRange'] == [23, 24])
        self.assertEqual(group['questions'][0]['prompt'], group['questions'][1]['prompt'])


if __name__ == '__main__':
    unittest.main()
