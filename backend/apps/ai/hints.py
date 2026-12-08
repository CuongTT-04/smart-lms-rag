"""Server-owned reading steps based on public tasks and model-selected sources."""
import hashlib
import json
import re
import unicodedata

from apps.documents.exceptions import DocumentError
from apps.documents.retrieval_scope import resolve_scope
from .models import ChatResponseRecord
from .policy import enforce_chat_policy


def prepare_hint(user, data):
    exercise = enforce_chat_policy(user, data)
    selectors = {key: str(data.get(key) or '') for key in (
        'course_id', 'classroom_id', 'session_id', 'assessment_id', 'question_id')}
    selectors['document_ids'] = data.get('document_ids')
    session_id = data.get('session_id')
    if not session_id:
        from apps.courses.assessment_models import Assessment
        session_id = Assessment.objects.values_list('session_id', flat=True).get(pk=exercise['assessment_id'])
    scope = resolve_scope(user, data['course_id'], data.get('classroom_id'),
                          session_id, data.get('document_ids'), 'hint')
    selectors['versions'] = list(scope.allowed_version_ids)
    fingerprint = hashlib.sha256(json.dumps(
        [selectors, exercise], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    step = 0
    history = []
    if data.get('previous_hint_id'):
        previous = ChatResponseRecord.objects.filter(
            pk=data['previous_hint_id'], user=user).first()
        if not previous or not previous.hint_state:
            raise DocumentError('NOT_FOUND', 'Lượt gợi ý không khả dụng.', 404)
        if previous.hint_state['fingerprint'] != fingerprint:
            raise DocumentError('SCOPE_CHANGED', 'Bài hoặc câu hỏi đã thay đổi. Hãy mở lại gợi ý.', 409)
        step = previous.hint_state['step']
        history = previous.hint_state.get('history', [])[-3:]
    if data.get('hint_action') == 'next_step':
        step = min(step + 1, 2)
    return exercise, dict(fingerprint=fingerprint, step=step, history=history)




def select_exercise_requirement(exercise, question):
    """Resolve an ordinal against the teacher's public numbered task, not a PDF page."""
    if exercise.get('kind') != 'TEXT':
        return None
    normalized = ''.join(c for c in unicodedata.normalize('NFKD', question.lower().replace('đ', 'd'))
                         if not unicodedata.combining(c))
    if re.search(r'\b(ca|tat ca|moi|cac)\s+(?:\w+\s+)?yeu cau\b', normalized):
        return None
    ordinals = dict(nhat=1, mot=1, hai=2, ba=3, tu=4, bon=4, nam=5, sau=6, bay=7, tam=8, chin=9, muoi=10)
    matches = list(re.finditer(r'\b(?:yeu cau|cau|y|phan|muc)\s+(?:(?:thu|so)\s+)?(\d{1,2}|nhat|mot|hai|ba|tu|bon|nam|sau|bay|tam|chin|muoi)\b', normalized))
    if not matches:
        return None
    if len(matches) != 1 or re.match(r'\s*(?:va|,|den|-)\s*(?:thu\s+)?(?:\d|hai|ba|tu|bon|nam)', normalized[matches[0].end():]):
        return None
    value = matches[0].group(1)
    number = int(value) if value.isdigit() else ordinals[value]
    text = exercise.get('description', '')
    markers = list(re.finditer(r'(?mi)^[ \t]*(?:[-*][ \t]+)?(?:(?:câu|yêu cầu|ý|phần)[ \t]+)?(\d{1,2})[.):][ \t]+', text))
    tasks = {}
    for index, marker in enumerate(markers):
        key = int(marker.group(1))
        content = text[marker.end():markers[index+1].start() if index+1 < len(markers) else len(text)]
        content = re.split(r'\n[ \t]*\n', content.strip(), maxsplit=1)[0].strip()
        if key in tasks:
            raise DocumentError('CONTEXT_REQUIRED', 'Đề có mục đánh số trùng nhau. Hãy nêu nguyên văn yêu cầu cần hỗ trợ.', 400)
        tasks[key] = content
    if number not in tasks or not tasks[number]:
        raise DocumentError('CONTEXT_REQUIRED', 'Chưa xác định được yêu cầu này trong đề. Hãy nêu nguyên văn yêu cầu cần hỗ trợ.', 400)
    return dict(number=number, text=tasks[number])

def source_location_hint(question, citations):
    """Render navigation from already-authorized citation metadata, never model page guesses."""
    normalized = ''.join(c for c in unicodedata.normalize('NFKD', question.lower().replace('đ', 'd'))
                         if not unicodedata.combining(c))
    location = re.search(r'\b(o dau|trang nao|muc nao|phan nao|doan nao|cho nao|vi tri nao)\b', normalized)
    resource = re.search(r'\b(hoc lieu|tai lieu|pdf|trang|muc|phan|doan|doc|tim|nguon|sach|chuong)\b', normalized)
    if not location or not resource:
        return None
    rows, seen = [], set()
    for citation in citations:
        title, page, label = (citation.get(key) for key in ('document_title', 'page_number', 'label'))
        if not isinstance(title, str) or not title.strip() or type(page) is not int or page < 1 or type(label) is not int or label < 1:
            continue
        key = (citation.get('document_id'), citation.get('version_id'), title, page)
        if key in seen:
            continue
        seen.add(key)
        clean = lambda value: ' '.join(value.replace('[', '(').replace(']', ')').split())[:240]
        section = citation.get('section_title')
        location = f'“{clean(title)}”, trang PDF {page}'
        if isinstance(section, str) and section.strip():
            location += f', mục “{clean(section)}”'
        rows.append(f'- {location} [{label}].')
    if not rows:
        return None
    return ('Bạn có thể đọc đoạn nguồn liên quan tại:\n\n' + '\n'.join(rows) +
            '\n\nNhấn vào số trích dẫn để mở đúng vị trí, rồi đối chiếu đoạn đó với ý bạn đang làm trong đề.')

def apply_hint(result, exercise, state, action, question):
    if result['status'] != 'ANSWERED' or not result['citations']:
        return None
    navigation = source_location_hint(question, result['citations'])
    if navigation is not None:
        result['answer'] = navigation
    result['hint'] = dict(step=state['step'], action=action, can_advance=state['step'] < 2)
    # Each immutable result is a branch point. Concurrent retries cannot skip steps.
    return {**state, 'history': (state['history'] + [dict(user=question, assistant=result['answer'])])[-3:]}
