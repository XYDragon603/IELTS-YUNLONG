import sys
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend/scripts'))
from legacy_answer_keys import read_key, variants, written_forms
from validate_cambridge_import import page_evidence_traceable


class SourceAnswerKeyTest(unittest.TestCase):
    def test_two_required_words_are_one_answer_in_either_order(self):
        with fitz.open() as document:
            page = document.new_page(width=600, height=800)
            for y, value in [(50, 'Section 4, Questions 31-40'), (80, '31 feed'),
                             (100, '32 IN EITHER ORDER'), (160, '33 restrictions')]:
                page.insert_text((40, y), value)
            page.insert_text((80, 120), 'metal')
            page.insert_text((80, 140), 'leather')
            answer = read_key(document, 1)['answers']['32']
            self.assertEqual(set(answer['accepted']), {'metal leather', 'leather metal'})
            self.assertIn('32 IN EITHER ORDER', answer['rawOcr'])
            self.assertGreater(answer['source']['boundingBox'][2], 140/800)

    def test_optional_suffixes_keep_word_boundaries(self):
        self.assertEqual(set(variants('catalog(ue)s')), {'catalogs', 'catalogues'})
        self.assertEqual(set(variants('(free) drink(s)')), {'drink', 'drinks', 'free drink', 'free drinks'})
        self.assertEqual(variants('NOTGIVEN'), ['NOT GIVEN'])

    def test_written_forms_add_notation_but_not_other_answers(self):
        self.assertEqual(written_forms(['3,000-4,000']), ['3,000-4,000', '3000-4000'])
        self.assertEqual(written_forms(['12.5 %']), ['12.5 %', '12.5%'])
        self.assertEqual(written_forms(['10, 4.30']), ['10, 4.30'])
        self.assertEqual(written_forms(['Monday, Thursday']), ['Monday, Thursday'])
        self.assertIn('metal and leather', written_forms(['metal leather'], both=True))

    def test_heard_answers_accept_the_usual_ways_of_writing_them(self):
        def heard(value, **options): return written_forms([value], listening=True, **options)
        self.assertEqual(heard('4'), ['4', 'four'])
        self.assertEqual(heard('2 years'), ['2 years', 'two years'])
        self.assertEqual(heard('45'), ['45'])
        self.assertEqual(heard('car-park'), ['car-park', 'car park'])
        self.assertTrue({'June 28', '28th June', 'June 28th'} <= set(heard('28 June')))
        self.assertIn('22nd of October', heard('October 22nd'))
        self.assertEqual(heard('10.50'), ['10.50'])
        self.assertEqual(heard('1.30', is_time=True), ['1.30', '1:30'])
        self.assertEqual(written_forms(['4', 'meta-analysis']), ['4', 'meta-analysis'])

    def test_page_evidence_requires_actual_cached_text_and_current_hash(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / '.cache/cambridge-importer/source/questions.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'pages': [{'pdfPage': 3, 'lines': [{'text': 'Actual source question'}]}]}), encoding='utf-8')
            evidence = {'evidenceGranularity': 'page', 'boundingBox': [0, 0, 1, 1], 'pdfPage': 3,
                        'evidenceCachePath': path.relative_to(root).as_posix(),
                        'ocrFileSha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'rawOcr': 'Actual source question'}
            self.assertTrue(page_evidence_traceable([{'source': evidence}], root))
            evidence['rawOcr'] = 'Invented OCR quotation'
            self.assertFalse(page_evidence_traceable([{'source': evidence}], root))
            evidence['rawOcr'] = 'Actual source question'
            path.write_text('{}', encoding='utf-8')
            self.assertFalse(page_evidence_traceable([{'source': evidence}], root))


if __name__ == '__main__':
    unittest.main()
