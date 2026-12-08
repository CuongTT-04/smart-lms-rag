"""Natural tutoring policy runs in Django; Kaggle only executes bounded completion."""
from .remote_provider import RemoteModelProvider
from .integration import visible_exercise
from .providers.base import GenerationError
from .backend_inference import document_error
from .rag.natural_tutoring import generate

def generate_hint(*, question, contexts, exercise, config, tutoring,
                  model_profile='tuned_rag', before_request=None):
    try:
        provider = RemoteModelProvider(config, model_profile=model_profile, before_request=before_request)
        return generate(provider, question=question, contexts=contexts,
                        exercise=visible_exercise(exercise), tutoring=tutoring).to_dict()
    except GenerationError as error:
        raise document_error(error) from error
