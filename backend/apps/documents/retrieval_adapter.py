"""Permission boundary for an injected W3 retriever; no model or index mocks here."""
import math
from .exceptions import DocumentError
from .models import DocumentVersion
from .retrieval_contracts import Chunk,RetrievalScope
from .retrieval_scope import resolve_scope


def live_scope(user,scope):
    if not isinstance(scope,RetrievalScope) or scope.user_id!=str(user.pk):
        raise DocumentError('INVALID_SCOPE','Server-owned scope required.',400)
    current=resolve_scope(user,scope.course_id,scope.classroom_id,scope.session_id,
                          scope.document_ids,scope.mode,scope.preview,strict_document_ids=False)
    if current!=scope:raise DocumentError('SCOPE_CHANGED','Sources changed. Resolve scope again.',409)
    return current


def assert_scope_and_citations_live(user, scope, *, citations=()):
    """Re-verify live scope and every cited (document_id, version_id, page_number)."""
    from .retrieval_scope import verify_citation_access
    current = live_scope(user, scope)
    for citation in citations:
        verify_citation_access(
            user,
            document_id=citation.get('document_id'),
            version_id=citation.get('version_id'),
            page_number=citation.get('page_number'),
            scope=current,
        )
    return current


def retrieve_authorized(user,query,scope,retriever,top_k=5,*,catalog,include_procedure_continuations=False,
                        qa_reranker=None):
    """Catalog must come from load_catalog(server_owned_manifest), not request data.

    Provider interface: search(query=..., allowed_version_ids=tuple, top_k=int)
    returns a list of {chunk_id, score}; provider text/source are never trusted.
    """
    if not isinstance(query,str) or not query.strip() or len(query)>8000:
        raise DocumentError('INVALID_QUERY','A nonempty query up to 8000 characters is required.',400)
    if type(top_k) is not int or not 1<=top_k<=10:
        raise DocumentError('INVALID_TOP_K','top_k must be an integer between 1 and 10.',400)
    current=live_scope(user,scope)
    if not current.allowed_version_ids:return []
    rerank = qa_reranker if current.mode == 'qa' else None
    candidate_k = top_k
    if rerank is not None:
        from apps.ai.retrieval.reranker import CANDIDATE_LIMIT
        candidate_k = CANDIDATE_LIMIT
    # An explicitly selected published source absent from the loaded catalog is
    # an indexing/runtime problem, not a negative academic search result.
    if current.document_ids:
        indexed_versions = {chunk.version_id for chunk in catalog.values() if isinstance(chunk, Chunk)}
        if set(current.allowed_version_ids) - indexed_versions:
            raise DocumentError('RETRIEVAL_NOT_READY',
                'Học liệu đã chọn chưa sẵn sàng cho AI. Chờ lập chỉ mục hoàn tất rồi thử lại.', 503)
    try:hits=retriever.search(query=query.strip(),allowed_version_ids=current.allowed_version_ids,top_k=candidate_k)
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError('RETRIEVAL_UNAVAILABLE','Retrieval service/index unavailable.',503) from exc
    live_scope(user,current)
    if not isinstance(hits,list) or len(hits)>candidate_k:
        raise DocumentError('INVALID_RETRIEVAL','Invalid retrieval output.',503)
    versions={str(v.pk):v for v in DocumentVersion.objects.filter(pk__in=current.allowed_version_ids)}
    def verified_result(cid, score):
        chunk=catalog.get(cid)
        if not isinstance(chunk, Chunk):
            raise DocumentError('INVALID_RETRIEVAL','Unknown chunk.',503)
        version=versions.get(chunk.version_id)
        if (not version or chunk.chunk_id!=cid or chunk.course_id!=current.course_id
                or chunk.document_id!=str(version.document_id) or chunk.source_checksum!=version.checksum_sha256
                or type(chunk.page_number) is not int or not 1<=chunk.page_number<=version.page_count):
            raise DocumentError('INVALID_RETRIEVAL','Chunk provenance does not match allowed source.',503)
        return {'chunk_id':cid,'score':score,'text':chunk.text,
            'source':{'course_id':chunk.course_id,'document_id':chunk.document_id,'version_id':chunk.version_id,
                      'document_title':chunk.document_title,'page_number':chunk.page_number,'section_title':chunk.section_title}}

    seen=set();results=[]
    for hit in hits:
        if not isinstance(hit,dict):raise DocumentError('INVALID_RETRIEVAL','Invalid retrieval hit.',503)
        cid=hit.get('chunk_id');score=hit.get('score')
        if not isinstance(cid,str) or type(score) not in (int,float):
            raise DocumentError('INVALID_RETRIEVAL','Invalid chunk ID or score type.',503)
        try:score=float(score)
        except (ValueError,OverflowError) as exc:
            raise DocumentError('INVALID_RETRIEVAL','Invalid score range.',503) from exc
        if cid in seen or not math.isfinite(score):
            raise DocumentError('INVALID_RETRIEVAL','Duplicate chunk or invalid score.',503)
        seen.add(cid)
        results.append(verified_result(cid, score))
    results.sort(key=lambda hit:(-hit['score'],hit['chunk_id']))
    if rerank is not None:
        results = rerank.rank(query.strip(), results, current.allowed_version_ids)[:top_k]
    if include_procedure_continuations and current.mode == 'qa' and results and top_k > 1:
        from apps.ai.rag.conversation import continues_procedure, starts_procedure

        pages = {}
        hit_versions = {hit['source']['version_id'] for hit in results}
        for chunk in catalog.values():
            if isinstance(chunk, Chunk) and chunk.version_id in hit_versions:
                pages.setdefault((chunk.version_id, chunk.page_number), []).append(chunk)
        by_id = {hit['chunk_id']: hit for hit in results}
        for hit in results:
            anchor = catalog[hit['chunk_id']]
            if not starts_procedure(anchor):
                continue
            chain = [anchor]
            while len(chain) < top_k:
                previous = chain[-1]
                next_page = pages.get((previous.version_id, previous.page_number + 1), ())
                matches = [chunk for chunk in next_page if continues_procedure(previous, chunk)]
                if len(matches) != 1:
                    break
                chain.append(matches[0])
            if len(chain) > 1:
                chain_ids = {chunk.chunk_id for chunk in chain}
                # Keep the first confidently detected procedure together inside the existing limit.
                procedure = [by_id.get(chunk.chunk_id) or verified_result(chunk.chunk_id, hit['score'])
                             for chunk in chain]
                results = (procedure + [row for row in results if row['chunk_id'] not in chain_ids])[:top_k]
                break
    # Final live checks also cover mutations between provider return and provenance validation.
    live_scope(user,current)
    for i,hit in enumerate(results):hit['rank']=i+1
    return results
