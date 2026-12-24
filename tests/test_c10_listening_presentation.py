"""C10 listening presentation and scoring-boundary regression checks."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]/'resources/cambridge/c10'


def papers():
    for t in range(1, 5):
        folder = ROOT/f'test-{t}'
        yield t, json.loads((folder/'listening.json').read_text(encoding='utf-8')), json.loads((folder/'listening-layouts.json').read_text(encoding='utf-8'))


class C10ListeningPresentationTest(unittest.TestCase):
    def test_all_points_have_one_native_or_inline_presentation(self):
        totals = [0, 0, 0, 0]
        for t, paper, document in papers():
            questions = {q['number']: q for p in paper['parts'] for q in p['questions']}
            inline = [n for layout in document['layouts'] for n in layout['questionNumbers']]
            groups = [g for p in paper['parts'] for g in p['questionGroups']]
            native = [n for g in groups for n in g['questionNumbers']]
            self.assertEqual(sorted(inline+native), list(range(1, 41)))
            self.assertEqual(sorted(inline), sorted(n for n, q in questions.items() if q['type']=='text'))
            self.assertEqual([len(inline), len(native)], {1:[33,7],2:[20,20],3:[20,20],4:[22,18]}[t])
            self.assertEqual(document['source']['sha256'], paper['sources']['paper']['sha256'])
            self.assertFalse(paper['verified'])
            for layout in document['layouts']:
                def text_fields(value):
                    if isinstance(value, list):
                        return ' '.join(text_fields(child) for child in value)
                    if isinstance(value, dict):
                        return text_fields(value.get('text',''))
                    return str(value)
                content = text_fields(layout.get('rows', layout.get('lines')))
                self.assertEqual(sorted(map(int,re.findall(r'\{\{(\d+)\}\}',content))), layout['questionNumbers'])
            totals = [a+b for a,b in zip(totals,[len(inline),len(native),len(document['layouts']),len(groups)])]
        self.assertEqual(totals, [95,65,13,17])

    def test_paired_questions_keep_two_scoring_points_and_one_shared_prompt(self):
        pairs = 0
        for _, paper, _ in papers():
            questions = {q['number']: q for p in paper['parts'] for q in p['questions']}
            for part in paper['parts']:
                for g in part['questionGroups']:
                    if g['kind']!='multiple': continue
                    pairs += 1
                    first, second = [questions[n] for n in g['questionNumbers']]
                    self.assertEqual(first['numbers'],g['questionNumbers'])
                    self.assertEqual(first['numbers'],second['numbers'])
                    self.assertEqual(first['accepted'],second['accepted'])
                    self.assertEqual(first['prompt'],second['prompt'])
                    self.assertEqual(first['options'],second['options'])
                    self.assertEqual(first['maxChoices'],2)
                    self.assertEqual(len(first['accepted']),2)
                    self.assertEqual(len(first['options']),5)
        self.assertEqual(pairs,6)

    def test_matching_banks_are_shared_and_every_accepted_letter_exists(self):
        points = 0
        for _, paper, _ in papers():
            for part in paper['parts']:
                by_number = {q['number']: q for q in part['questions']}
                for g in part['questionGroups']:
                    for n in g['questionNumbers']:
                        q = by_number[n]
                        self.assertTrue(set(q['accepted']) <= {o['value'] for o in q['options']})
                        self.assertTrue(all(o['label'] and o['label'] != o['value'] for o in q['options']))
                        self.assertEqual(q['source']['pdfPage'],g['review']['sourcePdfPages'][0])
                        self.assertIn('originalPrompt',q)
                        if g['kind']=='matching':
                            points += 1
                            self.assertEqual(q['options'],g['options'])
                    self.assertTrue(g['instructions'])
        self.assertEqual(points,22)

    def test_cross_page_groups_and_kitchen_table_keep_source_structure(self):
        source_pages = {(2,7):28,(2,8):29,(2,39):34,(2,40):35,(3,35):57,(3,36):58}
        for t,paper,document in papers():
            for p in paper['parts']:
                for q in p['questions']:
                    if (t,q['number']) in source_pages:
                        self.assertEqual(q['source']['pdfPage'],source_pages[t,q['number']])
            if t==4:
                kitchen=next(l for l in document['layouts'] if l['questionNumbers']==[7,8,9,10])
                self.assertEqual(kitchen['kind'],'table')
                self.assertEqual(kitchen['rows'][0][0]['rowSpan'],2)
                self.assertEqual([len(row) for row in kitchen['rows']],[3,2,3])


if __name__ == '__main__': unittest.main()
