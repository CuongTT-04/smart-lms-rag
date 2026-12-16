"""Question relevance and independent checks on the cited answer."""
from functools import lru_cache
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


_SOURCE_PREFIX = re.compile(
    r'^(?:theo |trong )?(?:tai lieu|hoc lieu|bai giang|slide|van ban)(?: nay)?'
    r'(?: nhac den| de cap den)?(?:[,:\s]+|$)')
_FUNCTION = r'(?:chuc nang|vai tro|nhiem vu|tac dung|cong dung)'
_TOKEN = re.compile(r'[^\W_]+')
_HISTORY = '\nChủ đề câu hỏi trước:'


def _requested_topic(question):
    """Only explicit single-topic requests; never infer topics from the answer."""
    text = normalized_text(question.split(_HISTORY, 1)[0]).strip(' ?.!:;')
    text = re.sub(r'^(?:hay |vui long |cho toi biet |cho biet )+', '', text)
    text = _SOURCE_PREFIX.sub('', text)
    function = None if _HISTORY in question else (
        re.fullmatch(rf'{_FUNCTION} cua (.+?) la gi', text)
        or re.fullmatch(rf'(.+?) (?:co {_FUNCTION} (?:gi|nao)|(?:duoc )?dung de lam gi)', text))
    match = (function or re.fullmatch(r'(.+?)\s+la (?:gi|ai)', text)
             or re.fullmatch(r'(?:giai thich|trinh bay|neu|mo ta)(?: ve)?\s+(.+)', text))
    if not match:
        return None
    topic = re.sub(r'^(?:(?:qua trinh|co che|khai niem|dinh nghia)(?: ve| cua)?\s+)+', '', match[1])
    if re.search(r'\b(?:va|hay|so sanh|phan biet|tai sao|nhu the nao)\b', topic):
        return None
    if not _words(topic) and (_HISTORY in question or topic in {
            'no', 'day', 'do', 'nay', 'gi', 'them', 'ro hon', 'them nua', 'chi tiet hon'}):
        return None
    return ' '.join(_TOKEN.findall(topic)) or None


def _topic_support(topic, sources):
    if any(' ' + topic + ' ' in source for source in sources):
        return True
    # A long explanation request often contains a whole clause. Keep short
    # subjects exact, and require both ordered phrases and coverage for clauses.
    keywords = _words(topic)
    required = set(keywords)
    if len(required) < 5:
        return False
    triples = set(zip(keywords, keywords[1:], keywords[2:]))
    for source in sources:
        words = _words(source)
        if (len(required.intersection(words)) / len(required) >= 2 / 3
                and triples.intersection(zip(words, words[1:], words[2:]))):
            return True
    return False


def _phrase_support(question, sources):
    """Keep contiguous Vietnamese phrases even if folding removes every keyword."""
    text = _SOURCE_PREFIX.sub('', normalized_text(question))
    text = re.sub(r'^trich (?:lai )?(?:noi dung |nguyen van )?', '', text)
    words = _TOKEN.findall(text)
    width = max(4, (len(words) + 1) // 2)
    if width <= len(words) <= 64 and _HISTORY not in question:
        required = terms(text)
        for source in sources:
            # A shared title cannot establish an unrelated attribute. A year
            # can be given by its digits without the literal word "năm".
            missing = required.difference(source.split())
            if missing and not (missing == {'nam'} and re.search(r'\b\d{4}\b', source)):
                continue
            if any(' ' + ' '.join(words[i:i + width]) + ' ' in source
                   for i in range(len(words) - width + 1)):
                return True
    # In list requests, count the items rather than the repeated formatting instruction.
    if re.search(r'\b(?:liet ke|ke ten)\b', text):
        items = terms(text) - {'liet', 'ke', 'ten', 'slide', 'the', 'nhac'}
        return len(items) >= 2 and any(items <= set(source.split()) for source in sources)
    return False


def semantic_check_for_hit(hit, embedding):
    """One request-local second opinion on the first authorized, reranked passage.

    BGE-M3 cosine alone can be high for unrelated questions about the same
    entity. Require a shared identifier AND similarity after masking it.
    The two QA entry points share this computation; nothing is sent to the LLM.
    """
    score = hit.get('score')
    source = hit['text']

    @lru_cache(maxsize=1)
    def check(question, sources):
        if (source not in sources or type(score) not in (float, int) or not .60 <= score <= 1.001
                or _HISTORY in question or not hasattr(embedding, 'embed_chunks')):
            return False
        identifiers = set(re.findall(r'\b[A-Z][A-Z0-9]{1,14}\b', question))
        if not identifiers or not identifiers <= set(_TOKEN.findall(source)):
            return False

        def mask(text):
            return ' '.join(word for word in _TOKEN.findall(text) if word not in identifiers)

        query, passage = mask(question), mask(source)
        if len(terms(query)) < 2 or len(terms(passage)) < 2:
            return False
        from ..embeddings.base import EmbeddingError
        try:
            left, right = embedding.embed_chunks([
                dict(chunk_id='query', text=query), dict(chunk_id='passage', text=passage)
            ]).vectors
        except EmbeddingError:
            return False
        return float(left.dot(right)) >= .50

    return check


def question_has_support(question, contexts, *, semantic_check=None):
    """Screen relevance per passage. Output still needs independent citation checks."""
    texts = tuple(c['text'] if isinstance(c, dict) else c.text for c in contexts)
    if not texts:
        return False
    # A request for the content of the selected material has no specific
    # subject to match. Do not discard extra subject words in such requests.
    if re.fullmatch(r'(?:trinh bay |noi ve |co |gom )?noi dung(?: chinh)?(?: gi| nao| la gi)?',
                    _SOURCE_PREFIX.sub('', normalized_text(question).strip(' ?!.'))):
        return True
    sources = [' ' + ' '.join(_TOKEN.findall(normalized_text(text))) + ' ' for text in texts]

    topic = _requested_topic(question)
    if topic:
        return _topic_support(topic, sources)
    anchors = _words(question)
    if not anchors:
        return True  # Generic follow-ups still use authorized conversation context.
    required = set(anchors)
    pairs = set(zip(anchors, anchors[1:]))
    # A meaningful three-word phrase can also include a stopword, e.g.
    # "quản lý dự án". Do not require such phrases to survive token pruning.
    raw = _TOKEN.findall(normalized_text(question))
    phrases = {triple for triple in zip(raw, raw[1:], raw[2:]) if required.intersection(triple)}
    for source in sources:
        tokens = source.split()
        words = [word for word in tokens if len(word) > 1 and word not in _STOP]
        overlap = required & set(words)
        if len(required) == 1:
            if overlap:
                return True
        elif len(overlap) >= 2 and len(overlap) / len(required) >= .5:
            # At borderline coverage, scattered syllables alone are weak evidence.
            if (len(required) < 5 or len(overlap) / len(required) >= 2 / 3
                    or pairs.intersection(zip(words, words[1:]))
                    or phrases.intersection(zip(tokens, tokens[1:], tokens[2:]))):
                return True
    if _phrase_support(question, sources):
        return True
    return semantic_check is not None and semantic_check(question, texts)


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
