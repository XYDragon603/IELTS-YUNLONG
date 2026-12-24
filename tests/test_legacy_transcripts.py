import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / 'backend/scripts'))
from repair_legacy_transcripts import apply_checked, fix_speakers, fix_tags, references, refresh_evidence, tidy


class LegacyTranscriptTests(unittest.TestCase):
    def test_tidy(self):
        for raw, expected in {
            'Wait . . . urn, yes': 'Wait ... um, yes',
            "It' s fine": "It's fine",
            'a T -H-0-M-S-0 -N': 'a T-H-O-M-S-O-N',
            'the Motel- and': 'the Motel- and',  # Ambiguous, so left to the checked list.
            'three- and seven-day': 'three- and seven-day',
            'an exam- it went': 'an exam – it went',
            'your self- QI5\nesteem': 'your self- QI5\nesteem',
            'reading room instead -\nmore': 'reading room instead –\nmore',
            'OK.\n----------------\nSo': 'OK.\nSo',
        }.items():
            self.assertEqual(tidy(raw), expected)

    def test_tags_follow_printed_order(self):
        self.assertEqual(fix_tags(['one QI1\ntwo Ql2\nthree QJ3'], 2, 5), ['one Q11\ntwo Q12\nthree Q13'])
        self.assertEqual(fix_tags(['one 011\nbus 012 leaves'], 2, 8), ['one Q11\nbus 012 leaves'])

    def test_speakers(self):
        texts, _ = fix_speakers(['LISA: Hi\nTONY : Yes\nLIS A: OK\nTONY: So\nLISA: Bye\nsuE: Hi\nNote: this'])
        self.assertEqual(texts, ['LISA: Hi\nTONY: Yes\nLISA: OK\nTONY: So\nLISA: Bye\nSUE: Hi\nNote: this'])
        self.assertEqual(fix_speakers(['STUDENT I: Hi\nSTUDENT 2: Yes'])[0], ['STUDENT 1: Hi\nSTUDENT 2: Yes'])

    def test_checked_fragments_match_exactly_once(self):
        self.assertEqual(apply_checked('the bave\narid all', [['bave arid', 'have and']]), ('the have\nand all', []))
        self.assertEqual(apply_checked('no no', [['no', 'yes']]), ('no no', [(2, 'no')]))
        once, _ = apply_checked('First', [['', 'MAN: Last. Q2']])
        self.assertEqual(once, 'First\nMAN: Last. Q2')
        self.assertEqual(apply_checked(once, [['', 'MAN: Last. Q2']])[0], once)
        self.assertEqual(apply_checked('First\na long way ofT.', [['', 'a long way off.']])[0], 'First\na long way off.')

    def test_references_and_evidence(self):
        self.assertEqual(references('a Q18/19/20\nb Q11 & 12\nc Q16-18 Q31', 2), [11, 12, 16, 17, 18, 19, 20])
        listening = {'parts': [{'number': 1, 'questions': [{'number': 1}, {'number': 2}]}]}
        segments = [{'id': 'x', 'questionRefs': [1], 'sourcePdfPages': [9]}]
        refresh_evidence(listening, {'parts': [{'part': 1, 'segments': segments}]})
        first, second = listening['parts'][0]['questions']
        self.assertEqual(first['transcriptEvidence'], {'segmentIds': ['x'], 'sourcePdfPage': 9})
        self.assertIsNone(second.get('transcriptEvidence'))


if __name__ == '__main__':
    unittest.main()
