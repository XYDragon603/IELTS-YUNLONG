"""Repair Cambridge 4-8 writing prompts and one wrong chart crop.

Text after "Write at least N words." is chart lettering picked up by the text
layer; the chart itself is shown as an image. Safe to run repeatedly.
"""
import json
import re

import fitz

from import_legacy_source_papers import ROOT, write
from ocr_extractor import compute_sha256
from skill_parsers import crop

WORDS = {'m~~jor': 'major', 'eleme11t': 'element', 'expectati011': 'expectation', '!50': '150', '197 4': '1974',
         'TASK Z': 'TASK 2', 't!W!': 'this?', 'suggest!': 'suggest?', "influence'!": 'influence?',
         'expenence.': 'experience.', 'disagree!': 'disagree?', 'Cf!mparisons': 'comparisons', 'a/!': 'all'}


def main():
    for book in range(4, 9):
        for test in range(1, 5):
            path = ROOT / f'resources/cambridge/c{book}/test-{test}/writing.json'
            original = path.read_bytes()
            data = json.loads(original)
            before = json.dumps(data)
            folder = ROOT / '.cache/backups/legacy-writing'
            for task in data['tasks']:
                text = re.sub(r'^Test ?[1-4]\n', '', task['prompt'])
                for old, new in WORDS.items():
                    text = re.sub(r'(?<!\S)' + re.escape(old) + r'(?!\S)', new, text)
                if task['number'] == 1:
                    text = re.sub(r'(Write at least \d+ words\.?)[\s\S]*$', r'\1', text)
                task['prompt'] = text
                # The crop was a thin strip of the Task 2 page heading.
                if (book, test, task['number']) == (6, 1, 1) and task['assets'][0]['sourcePdfPage'] != 33:
                    pdf = ROOT / data['sources']['paper']['path']
                    if compute_sha256(pdf) != data['sources']['paper']['sha256']:
                        raise ValueError('PDF hash does not match')
                    folder.mkdir(parents=True, exist_ok=True)
                    image = path.parent / task['assets'][0]['asset']
                    (folder / 'c6-t1-writing-task-1-chart.png').write_bytes(image.read_bytes())
                    with fitz.open(pdf) as document:
                        task['assets'][0] = {**task['assets'][0],
                                             **crop(document, 33, [.08, .04, .96, .96], path.parent, image.name)}
            if json.dumps(data) != before:
                folder.mkdir(parents=True, exist_ok=True)
                backup = folder / f'c{book}-t{test}-writing.json'
                if not backup.exists():
                    backup.write_bytes(original)
                write(path, data)
                print(f'C{book} T{test} writing updated')


if __name__ == '__main__':
    main()
