"""Conservative lexical relevance checks, not a semantic entailment certificate."""
import re
from .guardrails import normalized_text
from ..providers.base import GenerationError

_STOP = frozenset("""
ai anh ay ban bao bay bi biet cac cai can cau chi cho chung co con cua cung da dang dau day de
den dieu do doi duoc gi giai gioi gom hay he hien ho hoi hoc hon khi khong khai khac kia la lai
lam len lieu ly minh moi mot nao nay neu nhu nhung no noi o ong phai phan quan ra rang rat sao
se sau so su tai tap tat theo thi thong tin toi tong tren truoc trinh tu tung va van vay ve vi voi
y yeu dinh nghia niem chu de phan tich ro rang du nhat nhieu nhan xet trich tom tat thich tiep tuc hon them trong
""".split())


def terms(text):
    return {token for token in re.findall(r'[^\W_]+', normalized_text(text))
            if len(token) > 1 and token not in _STOP}


def _words(text):
    return [token for token in re.findall(r'[^\W_]+', normalized_text(text))
            if len(token) > 1 and token not in _STOP]


def _requested_topic(question):
    """Only explicit single-topic requests; never infer topics from the answer."""
    text = normalized_text(question.split('\nChủ đề câu hỏi trước:', 1)[0]).strip(' ?.!:;')
    text = re.sub(r'^(?:hay |vui long |cho toi biet |cho biet )+', '', text)
    match = (re.fullmatch(r'(.+?)\s+la (?:gi|ai)', text)
             or re.fullmatch(r'(?:giai thich|trinh bay|neu|mo ta)(?: ve)?\s+(.+)', text))
    if not match:
        return None
    topic = re.sub(r'^(?:(?:qua trinh|co che|khai niem|dinh nghia)(?: ve| cua)?\s+)+', '', match[1])
    if re.search(r'\b(?:va|hay|so sanh|phan biet|tai sao|nhu the nao)\b', topic):
        return None
    return ' '.join(re.findall(r'[^\W_]+', topic)) if _words(topic) else None


def question_has_support(question, contexts):
    """Screen relevance using subject phrases, not scattered syllable matches.

    This is a conservative lexical gate, not proof of semantic entailment.
    """
    source_words = [_words(context['text'] if isinstance(context, dict) else context.text)
                    for context in contexts]
    topic = _requested_topic(question)
    if topic:
        return any((' ' + topic + ' ') in (' ' + ' '.join(re.findall(r'[^\W_]+', normalized_text(
            context['text'] if isinstance(context, dict) else context.text))) + ' ')
                   for context in contexts)
    anchors = _words(question)
    if not anchors:
        return True  # Generic follow-ups still use authorized conversation context.
    required = set(anchors)
    pairs = set(zip(anchors, anchors[1:]))
    for words in source_words:
        overlap = required & set(words)
        if len(required) == 1:
            if overlap:
                return True
        elif len(overlap) / len(required) >= .5 and (len(overlap) >= 2 or pairs & set(zip(words, words[1:]))):
            return True
    return False


def validate_cited_answer(answer, references):
    """Check each sentence against its cited passages, including one final marker.

    Shared vocabulary is necessary here, but cannot certify factual accuracy.
    """
    for text, markers in re.findall(r'([^\n]+?)((?:\s*\[\d+\])+)', answer):
        labels = [int(label) for label in re.findall(r'\[(\d+)\]', markers)]
        cited = terms(' '.join(references.get(label, '') for label in labels))
        for sentence in re.split(r'(?<=[.!?;])\s+', text):
            claim = terms(sentence)
            if not claim:
                continue
            overlap = claim & cited
            if not overlap or (len(claim) >= 3 and len(overlap) / len(claim) < .25):
                error = GenerationError('INVALID_GENERATION', 'A sentence lacks lexical support in its cited passages.')
                error.validation_reason = 'EVIDENCE_QUOTE_MISMATCH'
                raise error


def validate_response_grounding(result, contexts):
    if result.status != 'ANSWERED':
        return
    sources = {context['source_id'] if isinstance(context, dict) else context.source_id:
               context['text'] if isinstance(context, dict) else context.text for context in contexts}
    references = {reference.label: sources.get(reference.source_id, '') for reference in result.references}
    validate_cited_answer(result.answer, references)
