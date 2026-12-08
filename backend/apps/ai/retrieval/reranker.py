"""BM25 and FAISS rank fusion over the requesting user's authorized corpus."""
from collections import Counter, defaultdict
from functools import lru_cache
import math
import re
import unicodedata


CANDIDATE_LIMIT = 20
_RANK_OFFSET = 60
_LEXICAL_WEIGHT = .5
_K1 = 1.2
_B = .75
_STOP_WORDS = frozenset(
    'ai bao bị cái các cần có còn của cũng đã đang đây để được đó gì hãy khi là lại làm nếu '
    'mà một này nào nên như những nó phải qua ra rằng rồi sẽ sau tại sao theo thì cho '
    'trên trong từ từng và về vì với vừa'.split()
)
_WORD = re.compile(r'[^\W_]+')


def _terms(text):
    normalized = unicodedata.normalize('NFKC', text).casefold()
    return [word for word in _WORD.findall(normalized)
            if word not in _STOP_WORDS and (len(word) > 1 or word.isdigit())]


class QAReranker:
    def __init__(self, catalog):
        self._versions = defaultdict(list)
        for chunk in catalog.values():
            counts = Counter(_terms(chunk.text))
            self._versions[chunk.version_id].append((chunk.chunk_id, counts, counts.total()))
        self._scoped_statistics = lru_cache(maxsize=16)(self._statistics)

    def _statistics(self, allowed_versions):
        documents = {
            chunk_id: (counts, length)
            for version in sorted(allowed_versions)
            for chunk_id, counts, length in self._versions.get(version, ())
        }
        frequency = Counter(word for counts, _ in documents.values() for word in counts)
        average_length = (sum(length for _, length in documents.values()) / len(documents)
                          if documents else 0)
        return documents, frequency, average_length

    def rank(self, query, candidates, allowed_versions):
        """Return the same verified candidates in the order used for context selection."""
        query_terms = set(_terms(query))
        if len(candidates) < 2 or not query_terms:
            return candidates
        documents, frequency, average_length = self._scoped_statistics(frozenset(allowed_versions))
        if not average_length:
            return candidates
        idf = {
            word: math.log1p((len(documents) - frequency[word] + .5) / (frequency[word] + .5))
            for word in query_terms if word in frequency
        }
        scores = []
        for hit in candidates:
            counts, length = documents[hit['chunk_id']]
            normalizer = _K1 * (1 - _B + _B * length / average_length)
            scores.append(sum(idf[word] * count * (_K1 + 1) / (count + normalizer)
                              for word, count in counts.items() if word in idf))
        if not any(scores):
            return candidates
        lexical_order = sorted(range(len(candidates)), key=lambda index: (-scores[index], index))
        lexical_rank = {index: rank for rank, index in enumerate(lexical_order, 1)}

        def fused_rank(index):
            score = 1 / (_RANK_OFFSET + index + 1) + _LEXICAL_WEIGHT / (_RANK_OFFSET + lexical_rank[index])
            return -score, index

        return [candidates[index] for index in sorted(range(len(candidates)), key=fused_rank)]


class DefinitionContextSelector:
    """Prioritize an explicit definition inside the same authorized candidate set."""
    def __init__(self, reranker=None):
        self.reranker = reranker

    def rank(self, query, candidates, allowed_versions):
        ordered = self.reranker.rank(query, candidates, allowed_versions) if self.reranker else candidates
        from apps.ai.rag.base import EvidenceContext
        from apps.ai.rag.conversation import definition_evidence
        contexts = [EvidenceContext(source_id='S'+str(index), chunk_id=hit['chunk_id'], text=hit['text'],
                                   **{key:value for key,value in hit['source'].items() if key!='course_id'})
                    for index,hit in enumerate(ordered,1)]
        definition = definition_evidence(query, contexts)
        if not definition:
            return ordered
        labels = {int(key.split('.')[0][1:])-1 for key in definition['evidence_ids']}
        return [row for index,row in enumerate(ordered) if index in labels] + [
                row for index,row in enumerate(ordered) if index not in labels]
