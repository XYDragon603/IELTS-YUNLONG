"""Restore selectable letters from explicit paper instructions, not answer keys.

When option text is not safely transcribed, the full source image remains the
question and the control shows letters only. This is not template verification.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def repair():
    count = questions = 0
    for book in (9, 10, 11):
        for test in range(1, 5):
            file = ROOT / f'resources/cambridge/c{book}/test-{test}/reading.json'
            data = json.loads(file.read_text(encoding='utf-8'))
            for passage in data['passages']:
                for group in passage['groups']:
                    if group['type'] not in ('multiple-choice', 'matching-features'):
                        continue
                    instructions = '\n'.join(group.get('context', '').splitlines()[:5])
                    if re.search(r'\bA,\s*B,\s*C\s+or\s+D\b', instructions):
                        letters = list('ABCD')
                    elif match := re.search(r'\bA\s*[-–—]\s*([B-J])\b', instructions):
                        letters = [chr(n) for n in range(ord('A'), ord(match[1]) + 1)]
                    else:
                        continue
                    options = group.get('options', [])
                    # A complete source list can stay. Ordinary words beginning
                    # Choose/According/DNA must never become C/A/D options.
                    if [o['value'] for o in options] == letters and not group.get('optionTextPending'):
                        continue
                    assets = group.get('assets') or ([group['asset']] if group.get('asset') else [])
                    if not assets or any(not (file.parent / a['asset']).is_file() for a in assets):
                        raise ValueError(f'C{book} T{test} {group["questionRange"]}: complete source images required')
                    group['options'] = [{'value': letter, 'label': '请对照上方原卷选项'} for letter in letters]
                    group['optionTextPending'] = True
                    group['optionRangeSource'] = {'method': 'explicit-question-instruction',
                                                  'text': instructions,
                                                  'pdfPage': group['source']['pdfPage']}
                    for q in group['questions']:
                        q.pop('options', None)
                    count += 1
                    questions += len(group['questions'])
            data['verified'] = False
            file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{count} groups / {questions} question controls use complete instruction-defined letter ranges')


if __name__ == '__main__':
    repair()
