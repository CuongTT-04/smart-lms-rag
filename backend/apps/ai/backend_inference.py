"""BE-owned RAG/summary pipeline using only raw tokenization/completion on Kaggle."""
from .remote_provider import RemoteModelProvider
from .rag import RAGPipeline, GenerationConfig
from .providers.base import GenerationError
from .integration import visible_exercise
from .rag.errors import public_validation_error
from apps.documents.exceptions import DocumentError


def document_error(error):
    if error.code in ('INVALID_GENERATION','EMPTY_OUTPUT'):
        return DocumentError(*public_validation_error('EMPTY_OUTPUT' if error.code=='EMPTY_OUTPUT' else getattr(error,'validation_reason',None)))
    if error.code=='INVALID_REQUEST':
        return DocumentError('INVALID_REQUEST','Yêu cầu không phù hợp với chính sách trợ lý.',400)
    allowed={'GENERATION_CONFIG_MISMATCH','GENERATION_TIMEOUT','OUTPUT_LIMIT_REACHED','INCOMPLETE_GENERATION',
             'OUT_OF_MEMORY','GENERATION_BUSY'}
    code=error.code if error.code in allowed else 'GENERATION_UNAVAILABLE'
    return DocumentError(code,'Dịch vụ suy luận chưa sẵn sàng hoặc chưa khớp giao thức backend.',429 if code=='GENERATION_BUSY' else 503)


class GroundedQAPipeline(RAGPipeline):
    def _generate_once(self, **arguments):
        result = super()._generate_once(**arguments)
        from .rag.grounding import validate_response_grounding
        validate_response_grounding(result, arguments['contexts'])
        return result


def generate_answer(*,question,mode,contexts,exercise,config,history=None,tutoring=None,model_profile='tuned_rag',before_request=None,semantic_check=None):
    try:
        if mode == 'qa':
            from .rag.grounding import question_has_support
            from .rag.conversation import retrieval_query
            if not question_has_support(retrieval_query(question, history), contexts, semantic_check=semantic_check):
                contexts = []
        provider=RemoteModelProvider(config,model_profile=model_profile,before_request=before_request)
        if mode == 'hint' and tutoring is not None:
            from .rag.natural_tutoring import generate
            return generate(provider, question=question, contexts=contexts,
                            exercise=visible_exercise(exercise), tutoring=tutoring).to_dict()
        pipeline_class = GroundedQAPipeline if mode == 'qa' else RAGPipeline
        pipeline=pipeline_class(provider,GenerationConfig(model=provider.config,prompt_version=config['prompt_version'],
                                                     temperature=config['temperature']))
        result=pipeline.generate_answer(question=question,mode=mode,contexts=contexts,exercise=visible_exercise(exercise),
                                        history=history,tutoring=tutoring)
        if any(reference.source_id not in result.trace.used_source_ids for reference in result.references):
            raise GenerationError('INVALID_GENERATION','Reference outside selected input')
        output=result.to_dict()
        if history is not None:output['_memory']=result.trace.memory
        return output
    except GenerationError as error:
        raise document_error(error) from error
    except (ValueError,KeyError,TypeError) as error:
        raise DocumentError('INVALID_REQUEST','Cấu hình hoặc yêu cầu trợ lý không hợp lệ.',400) from error


def summarize_step(*,phase,records,config,model_profile='tuned_rag',before_request=None):
    from .rag.summary import step
    try:
        return step(RemoteModelProvider(config,model_profile=model_profile,before_request=before_request),phase,records)
    except GenerationError as error:
        failure=document_error(error)
        if error.code=='INVALID_GENERATION':
            failure=DocumentError('SUMMARY_GENERATION_FAILED','Chưa tạo được bản tóm tắt hợp lệ.',503)
            failure.validation_reason=getattr(error,'validation_reason',None)
        raise failure from error
