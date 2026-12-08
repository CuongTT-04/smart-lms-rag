"""Conservative lexical relevance checks, not a semantic entailment certificate."""
import re
from .guardrails import normalized_text
from ..providers.base import GenerationError

_STOP = frozenset("""
ai anh ay ban bao bay bi biet cac cai can cau chi cho chung co con cua cung da dang dau day de
den dieu do doi duoc gi giai gioi gom hay he hien ho hoi hoc hon khi khong khai khac kia la lai
lam len lieu ly minh moi mot nao nay neu nhu nhung no noi o ong phai phan quan ra rang rat sao
se sau so su tai tap tat theo thi thong tin toi tong tren truoc trinh tu tung va van vay ve vi voi
y yeu dinh nghia niem chu de phan tich ro rang du nhat nhieu nhan xet trich tom tat thich tiep tuc
""".split())


def terms(text):
    return {token for token in re.findall(r'[^\W_]+', normalized_text(text))
            if len(token) > 1 and token not in _STOP}


def question_has_support(question, contexts):
    """Reject clearly unrelated retrieval; empty/generic questions defer to the model."""
    anchors = terms(question)
    if not anchors:
        return True
    available = terms(' '.join(context['text'] if isinstance(context, dict) else context.text for context in contexts))
    overlap = anchors & available
    return bool(overlap) and (len(anchors) < 4 or len(overlap) >= 2)


def validate_response_grounding(result, contexts):
    if result.status != 'ANSWERED':
        return
    sources = {context['source_id'] if isinstance(context, dict) else context.source_id:
               context['text'] if isinstance(context, dict) else context.text for context in contexts}
    references = {reference.label: sources.get(reference.source_id, '') for reference in result.references}
    for text, markers in re.findall(r'([^\n]+?)((?:\s*\[\d+\])+)', result.answer):
        claim = terms(text)
        if len(claim) < 3:
            continue
        labels = [int(label) for label in re.findall(r'\[(\d+)\]', markers)]
        cited = terms(' '.join(references.get(label, '') for label in labels))
        if len(claim & cited) / len(claim) < .25:
            error = GenerationError('INVALID_GENERATION', 'The answer has no sufficient lexical anchors in its cited passages.')
            error.validation_reason = 'EVIDENCE_QUOTE_MISMATCH'
            raise error
