"""Clean text the practice pages show directly: writing, speaking, reading, listening questions.

The book-specific replacements quote the papers, so they live in the gitignored
display_text_corrections.json. The rules here only handle layout damage: words broken
at a line end, page headers, and an article glued to the next word.

    python backend/scripts/repair_display_text.py            # list the changes
    python backend/scripts/repair_display_text.py --apply    # back up, then write
"""
import argparse, json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORRECTIONS = Path(__file__).with_name('display_text_corrections.json')
BACKUP = ROOT / '.cache/backups/display-text'
BOOKS = [b for b in range(4, 21) if b != 12]
READING_KEYS = ('text', 'prompt', 'label', 'context', 'instruction', 'choicePrompt', 'subtitle')
SKIP = {'source', 'sources', 'answer', 'assets', 'asset', 'needsReview', 'promptRepairs', 'curation', 'explanation'}
GLUED = re.compile(r"\b(An|an|A|a|The|It|it|In|New|Of|At|He|to|if)(accurate|account|alternative|any|broad|community|comparison|demand|demonstration|"
                   r"conclusion|change|collect|compare|description|detailed|disadvantage|emblem|estimate|is|larger?|list|longer|mention|move|"
                   r"night|number|possible|preliminary|recent|recommendation|reference|regular|related|research|result|reason|"
                   r"rough|segment|sense|species|statement|the|theory|wall|was|wild|writer)\b")
REAL = {'abroad'}  # not judged by how often a word appears: 'areference' appears 26 times
STILL_GLUED = {'ais', 'anis', 'awas', 'Awas', 'athe', 'Athe', 'thethe'}


def split_glued(text):
    def fix(match):
        whole = match[0]
        if whole.lower() in REAL or whole in STILL_GLUED:
            return whole
        head, tail = match[1], match[2]
        if head in ('It', 'it') and tail != 'is':
            return whole
        return f'{head} {tail}'
    text = GLUED.sub(fix, text)
    text = re.sub(r'\bltis\b', 'It is', text)
    return re.sub(r'\bifit is\b', 'if it is', text)


def rejoin(text, words, dash):
    """Join a word split over a line end; `dash` marks books whose OCR lost the space before a dash."""
    def broken(match):
        left, right = match[1], match[2]
        if right in ('and', 'or', 'to') and left != 'nose':
            return match[0].replace('\n', ' ')
        whole = left + right
        if whole.lower() in words and not left.lower() in ('self', 'non', 'well'):
            return whole
        return f'{left}-{right}'
    text = re.sub(r'\b([A-Za-z]{2,})-\n([a-z]+)', broken, text)
    if dash:
        text = re.sub(r'(?<=[A-Za-z0-9])- (?=(?!and\b|or\b)[a-z])', ' – ', text)
    return text


def full_stops(text):
    """OCR read many commas as full stops in the older papers: '... elderly. according to ...'."""
    def fix(match):
        word = match[2]
        if word in ('it', 'it\'s'):
            return f'{match[1]}. I{word[1:]}'
        return f'{match[1]}, {word}' if ' ' in match[0] else f'{match[1]},\n{word}'
    return re.sub(r"(?<![.\w])([A-Za-z]{3,})\.[ \n]([a-z][a-z']{2,}|it)\b", fix, text)


def page_headers(text):
    text = re.sub(r'(?:(?<=\n)|^)(?:\d{1,3}\n)?(?:Test ?[1-4]|Reading)(?:\n\d{1,3}(?=\n|$))?(?:\n|$)', '', text)
    return text.rstrip('\n')


def strip_border(text):
    """A dotted frame around the article was read as a stray I, j or l at both ends of each line."""
    edge = re.compile(r'(?m)^(?:[IlJj1!|\[\]{}] ?)+$\n?|^[IlJj1!|\[\]{}] (?=\S)| +[IlJj1!|\[\]{}]$| +$')
    if len(re.findall(r'(?m) [Ijl]$', text)) < 4:
        return text
    return edge.sub('', edge.sub('', text)).rstrip('\n')


def wide_commas(text):
    """Cambridge 13's OCR wrote a comma with a closing quote as one or two full-width commas."""
    text = re.sub(r'(?<=[.…]) ?，(?= ?[A-Za-z])', ' ', text)
    text = text.replace(',，', ',’ ').replace('，’', ',’').replace('’，', '’, ')
    text = re.sub(r'(?<=[A-Za-z]) ?，，', '’, ', text)
    return re.sub(r'，(?=\w)', ', ', re.sub(r'(’,|，) +', r'\1 ', text)).replace('’, \n', '’,\n')


def clean_reading(text, key, book, rules, words):
    if book == 10 and key == 'text':  # already read against the page; the tests pin its hash
        return text
    if key == 'text':
        text = strip_border(text)
    for old, new in rules:
        text = text.replace(old, new)
    if book == 13:
        text = wide_commas(text)
    if book >= 9 and key == 'prompt':
        text = re.sub(r'^(\d+)\s+(?:_{1,2}|[—~])\s*(?=[A-Za-z])', r'\1 ', text)
    if book >= 9:
        text = re.sub(r'(?m)^([A-H]) ?(?:[_~=]|—(?= [a-z])) ?(?=[A-Za-z])', r'\1 ', text)
        text = re.sub(r'\b(NOT GIVEN|FALSE|TRUE|YES|NO) ?_{1,2} (?=if )', r'\1 ', text)
        text = re.sub(r'(?m)^(\d{1,2})\s+[_~=—]\s+(?=[A-Z])|^(\d{1,2})\s+~(?=[A-Z])', lambda m: (m[1] or m[2]) + ' ', text)
    if book >= 9 and key in ('prompt', 'label'):
        text = rejoin(text, words, False)
    if key == 'text':
        text = page_headers(text)
        if book <= 7:
            text = full_stops(text)
        text = rejoin(text, words, book <= 8)
    if book >= 9:
        text = split_glued(text)
        text = re.sub(r'(?<=\b[A-D]\.)lt\b', 'It', text)
        text = re.sub(r'\bwe ll-(?=[a-z])', 'well-', text)
        text = re.sub(r'(?m)^([A-K])(?:- | — )(?=[A-Za-z])|^([CD])c (?=[A-Z])', lambda m: (m[1] or m[2]) + ' ', text)
        if book in (16, 18):
            text = re.sub(r"\bAl\b", 'AI', text)
    return text


PAIR_SUFFIX = re.compile(r' \((?:(?:Point|Part|Way|Reason|Advice|Problem|Tip|Skill) [12]|(?:First|Second) Choice|\d\d(?:-\d\d)?)\)$')


def clean_listening(data, rules):
    """Replace whole prompts and option labels, and drop the import's own '(Point 1)' markers."""
    exact, log = dict(rules), []
    for part in data['parts']:
        for question in part['questions']:
            for holder, key in [(question, 'prompt')] + [(o, 'label') for o in question.get('options') or [] if isinstance(o, dict)]:
                old = holder.get(key)
                if not isinstance(old, str):
                    continue
                new = PAIR_SUFFIX.sub('', exact.get(old, old)) if key == 'prompt' else exact.get(old, old)
                if new != old:
                    holder[key] = new
                    log.append((key, old, new))
    return log


def walk(node, visit):
    if isinstance(node, dict):
        for key, value in node.items():
            if key in SKIP or key.startswith(('before', 'previous', 'original')):  # kept as the record of earlier text
                continue
            if isinstance(value, str) and key in READING_KEYS:
                node[key] = visit(key, value)
            else:
                walk(value, visit)
    elif isinstance(node, list):
        for value in node:
            walk(value, visit)


def words_in_bank():
    """Words the papers use unbroken; enough to tell 'educa-tional' from 'land-based'."""
    seen = {}
    for path in (ROOT / 'resources/cambridge').glob('c*/test-*/*.json'):
        if path.stem in ('reading', 'audioscript'):
            for word in re.findall(r'(?<![-\w])[a-z]{4,}(?![-\w])', re.sub(r'-\\n[a-z]+|[a-z]+-\\n', ' ', path.read_text('utf-8')).replace('\\n', ' ')):
                seen[word] = seen.get(word, 0) + 1
    extra = json.loads(CORRECTIONS.read_text('utf-8')).get('words', [])
    return {word for word, count in seen.items() if count > 1} | set(extra)


def clean_speaking(data, prefix, rules):
    for part in data['parts']:
        name = f"{prefix}.{part['part']}"
        replacement = rules['speaking'].get(name)
        if replacement:
            source = part.get('source')
            part['topics'] = [{'title': t['title'], 'questions': [{'text': q, 'source': source} for q in t['questions']]} for t in replacement]
        for topic in part.get('topics') or []:
            kept = []
            for question in topic['questions']:
                if kept and f"{name}:{question['text']}" in rules['speakingJoin']:
                    kept[-1]['text'] += ' ' + question['text']
                    continue
                question['text'] = re.sub(r'^[•*¢]\s*', '', question['text'])
                kept.append(question)
            topic['questions'] = kept
            for holder, key in [(topic, 'title')] + [(q, 'text') for q in kept]:
                for old, new in rules['speakingText']:
                    if holder.get(key):
                        holder[key] = holder[key].replace(old, new)


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # the Windows console default cannot print bullets
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    rules = json.loads(CORRECTIONS.read_text('utf-8'))
    words, unused, changed = words_in_bank(), [], 0
    for book in BOOKS:
        for test in range(1, 5):
            for skill in ('writing', 'speaking', 'reading', 'listening'):
                path = ROOT / f'resources/cambridge/c{book}/test-{test}/{skill}.json'
                before = path.read_text('utf-8')
                data, prefix = json.loads(before), f'{book}.{test}'
                own = rules.get(skill, {}).get(prefix, [])
                log = []
                if skill == 'speaking':
                    clean_speaking(data, prefix, rules)
                elif skill == 'listening':
                    log = clean_listening(data, own)
                elif skill == 'writing':
                    for task in data['tasks']:
                        for old, new in own:
                            task['prompt'] = task['prompt'].replace(old, new)
                else:
                    for passage in data['passages']:
                        heads = tuple(rules['dropBlocks'].get(prefix, []))
                        if heads:
                            passage['blocks'] = [b for b in passage['blocks'] if not b['text'].startswith(heads)]
                    def visit(key, value):
                        after = clean_reading(value, key, book, own, words)
                        if after != value:
                            log.append((key, value, after))
                        return after
                    walk(data['passages'], visit)
                if skill != 'speaking':
                    unused += [f'{skill} {prefix}: {old!r}' for old, _ in own if old not in json.dumps(json.loads(before), ensure_ascii=False).replace('\\n', '\n')]
                after = json.dumps(data, ensure_ascii=False, indent=2) + ('\n' if before.endswith('\n') else '')
                if json.loads(before) == data:
                    continue
                changed += 1
                for key, old, new in log:
                    show(prefix, key, old, new)
                if args.apply:
                    keep = BACKUP / path.relative_to(ROOT / 'resources/cambridge')
                    if not keep.exists():
                        keep.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(path, keep)
                    path.write_text(after, 'utf-8', newline='\n')
    print(f'{changed} files', 'written' if args.apply else 'would change')
    if unused:
        print('replacements not found:', *unused, sep='\n  ')


def show(prefix, key, old, new):
    import difflib
    a, b = re.findall(r'\s|[^\s]+', old), re.findall(r'\s|[^\s]+', new)
    for op, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != 'equal':
            print(prefix, key, repr(''.join(a[max(0, i-2):j+2])), '=>', repr(''.join(b[k:l])))


if __name__ == '__main__':
    main()
