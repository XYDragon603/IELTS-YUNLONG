import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / 'backend/scripts'))
from rebuild_listening_transcripts import choose, evidence_for, finish, respell, split_row, tag_numbers


def words(text, start=100, gap=3):
    row, x = [], start
    for token in text.split():
        row.append((x, 10, x+len(token)*5, 20, token))
        x += len(token)*5+gap
    return row


class ListeningTranscriptRebuildTests(unittest.TestCase):
    def test_row_is_split_into_speaker_speech_and_tag(self):
        row = words('TOM:', 40) + words('Hello there', 140) + words('Q21/22', 480)
        label, speech, tags = split_row(row, 450)
        self.assertEqual((label, [w[4] for w in speech], tags), ('TOM', ['Hello', 'there'], ['Q21/22']))

    def test_name_called_out_is_not_a_label(self):
        self.assertIsNone(split_row(words('Hiroko?', 100), 450, ['HIROKO'])[0])

    def test_majority_and_ellipsis(self):
        readings = [words(t) for t in ('a new desian ...', 'a new design .', 'a new design ...', 'a new desion .')]
        self.assertEqual(choose(readings, {'a', 'new', 'design'})[0], ['a', 'new', 'design', '...'])

    def test_tags_follow_the_printed_order(self):
        self.assertEqual(tag_numbers([['Q3l']], 4, 30), [31])
        self.assertEqual(tag_numbers([['Q21/22']], 3, 20), [21, 22])

    def test_respell_changes_only_misread_words(self):
        counts = Counter({'glass': 9, 'goats': 9, 'in': 99, 'form': 9, 'the': 99, 'they': 99})
        self.assertEqual([respell(w, counts) for w in ('alass', 'coats,', 'inform', 'thev')], ['glass', 'coats,', 'inform', 'they'])

    def test_finish(self):
        self.assertEqual(finish(['on the 19".', 'It costs E 195 or £5', 'WOMAN: woman: – Right.', "In areas, and it's. Q34"]),
                         ['on the 19th.', 'It costs £195 or £5', 'WOMAN: Right.', "In areas, and it's Q34"])

    def test_evidence_reaches_the_answer(self):
        texts = ['A: Where is it?', 'B: By the river. Q1', 'A: And the name?', "B: It's Bridge House."]
        segments = [{'id': str(n), 'text': t, 'speaker': t[0], 'questionRefs': [1] if 'Q1' in t else [], 'sourcePdfPages': [5]} for n, t in enumerate(texts)]
        self.assertEqual(evidence_for({'number': 1, 'accepted': ['B']}, segments)['segmentIds'], ['0', '1'])
        self.assertEqual(evidence_for({'number': 1, 'accepted': ['Bridge House']}, segments)['segmentIds'], ['0', '1', '2', '3'])
        self.assertIsNone(evidence_for({'number': 2, 'accepted': ['x']}, segments))


if __name__ == '__main__':
    unittest.main()
