"""Extract only unambiguous slide lists, keeping page identity on each block."""
import re

from .conversation import (
    _CONTINUED_TITLE, _EXAMPLE, _evidence_lines, _procedure_sequences, _procedure_title,
    definition_topic, is_full_procedure_question, needs_history, numbered_procedure_steps,
)


def _lines(page):
    lines = _evidence_lines(page.text)
    if lines and re.search(rf'(?:^|\s){page.page_number}\s*/\s*\d+$', lines[-1]):
        lines.pop()
    return lines


def _steps(question, pages, history):
    followup = needs_history(question)
    if followup:
        question = next((t['question'] for t in reversed(history) if not needs_history(t['question'])), '')
    words = set(re.findall(r'\w+', question.casefold()))
    matches = []
    for chain in _procedure_sequences(pages):
        if len(chain) < 2 or not numbered_procedure_steps(chain[0].text):
            continue
        title = _CONTINUED_TITLE.sub('', _procedure_title(chain[0].text))
        topic = set(re.findall(r'\w+', title)) - set('quy trình tự chu kỳ kì xử lý các bước của'.split())
        # A cycle name can omit the trailing acronym and the verb "xử lý".
        heading = _CONTINUED_TITLE.sub('', _lines(chain[0])[0])
        short = re.sub(r'\s+[A-Z]{2,}$', '', heading).casefold().replace(' xử lý ', ' ')
        if topic and (topic <= words or (short.startswith('chu kỳ ') and short in question.casefold())):
            matches.append(chain)
    if len(matches) != 1:
        return []
    rows = []
    wrapped = False
    for page in matches[0]:
        lines = _lines(page)
        for number, start in numbered_procedure_steps(page.text):
            if number != len(rows) + 1 or start > len(lines):
                return []
            text = lines[start-1]
            for line in lines[start:]:
                if _EXAMPLE.match(line) or re.match(r'^(?:\d+[.)]\s|[#▶•])', line):
                    break
                wrapped = True
                if re.search(r'[a-z]-$', text) and re.match('[a-z]', line):
                    text = text[:-1] + line
                else:
                    text += ' ' + line
            rows.append((page, text))
    # Ordinary single-line steps already have a complete evidence ID per step.
    return rows if (wrapped or followup) and len(rows) <= 24 else []


def _definition(topic, pages):
    if not topic or not re.fullmatch('[a-z][a-z0-9]{1,9}', topic):
        return []
    key = topic.upper()
    entries = [(p, line.lstrip('▶• ')) for p in pages for line in _lines(p)
               if re.match(rf'^[▶•]\s*{key}\s*:\s*\([^)]+\)\s+\S', line)]
    if len(entries) != 1:
        return []
    glossary, _ = entries[0]
    for page in sorted(pages, key=lambda p: p.page_number):
        if (page.document_id, page.version_id) != (glossary.document_id, glossary.version_id):
            continue
        lines = _lines(page)
        if (len(lines) < 4 or not re.search(rf'\b{key}\s*[-–]', lines[1])
                or not lines[2].startswith('▶')):
            continue
        body = ' '.join(lines[2:]).lstrip('▶ ')
        if '▶' in body or '•' not in body or _EXAMPLE.match(body):
            continue
        body = re.sub(r',\s*\.\s*\.\s*\.(?= • )', '', body)
        entries.append((page, body.replace(': • ', ': ').replace(' • ', ', ')))
    return entries if len(entries) <= 4 else []


def slide_answer(question, pages, history):
    if is_full_procedure_question(question):
        rows = _steps(question, pages, history)
        separator = '\n'
    else:
        rows = _definition(definition_topic(question), pages)
        separator = '\n\n'
    if not rows or any(re.search(r'\[\d+\]', text) for _, text in rows):
        return None
    labels = {p.source_id: i for i, p in enumerate(pages, 1)}
    text = separator.join(f'{line} [{labels[p.source_id]}]' for p, line in rows)
    return text if len(text) <= 6000 else None
