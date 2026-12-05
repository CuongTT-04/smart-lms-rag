from datetime import timedelta

from django.db.models import Max, Q
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.notifications.models import Notification
from apps.documents.models import KnowledgeDocument
from .assessment_models import Assessment, AssessmentAttempt
from .classroom_results import _expire_quiz_drafts
from .models import ClassroomSession, CourseMember, Enrollment, StudentStudyVisit
from .permissions import can_view_classroom
from .progress_services import bulk_enrollment_progress

GRADE_KINDS = ['GRADE_PUBLISHED', 'RESULTS_PUBLISHED']


def require_student(actor):
    if actor.role != 'STUDENT' or not actor.is_active or actor.status != 'ACTIVE':
        raise PermissionDenied('Chỉ học viên đang hoạt động được xem không gian học tập này.')


def session_target(session):
    return dict(course_id=str(session.classroom.course_id), classroom_id=str(session.classroom_id),
        classroom_name=session.classroom.name, session_id=str(session.pk))


def record_visit(actor, session_id):
    require_student(actor)
    session = ClassroomSession.objects.select_related('classroom__course').filter(
        pk=session_id, removed_at__isnull=True, is_draft=False).first()
    if not session or not can_view_classroom(actor, session.classroom):
        raise NotFound('Buổi học không còn khả dụng.')
    StudentStudyVisit.objects.update_or_create(student=actor, defaults={'session': session})


def student_dashboard(actor):
    require_student(actor)
    now = timezone.now()
    enrollments = list(Enrollment.objects.filter(student__user=actor, status__in=['ACTIVE', 'COMPLETED'],
        classroom__removed_at__isnull=True, classroom__course__status='PUBLISHED',
        classroom__course__memberships__user=actor, classroom__course__memberships__role='STUDENT',
        classroom__course__memberships__status='ACTIVE').select_related('classroom__course', 'student__user')
        .order_by('-enrolled_at', 'id'))
    room_ids = [e.classroom_id for e in enrollments]
    sessions = list(ClassroomSession.objects.filter(classroom_id__in=room_ids, removed_at__isnull=True,
        is_draft=False).select_related('classroom__course').order_by('position', 'created_at', 'id'))
    assessments = list(Assessment.objects.filter(session_id__in=[s.pk for s in sessions],
        removed_at__isnull=True, is_published=True).select_related('session__classroom__course').order_by('due_at', 'id'))
    assessment_ids = [a.pk for a in assessments]
    _expire_quiz_drafts(assessment_ids, [actor.pk])
    attempts = list(AssessmentAttempt.objects.filter(assessment_id__in=assessment_ids, student=actor)
        .select_related('assessment__session__classroom__course')
        .annotate(result_at=Coalesce(Max('grade_history__created_at'), 'submitted_at', 'started_at'))
        .order_by('-result_at', '-id'))
    submitted_ids = {a.assessment_id for a in attempts if a.status == 'SUBMITTED'}
    draft_ids = {a.assessment_id for a in attempts if a.status == 'DRAFT'}
    tasks = []
    for assessment in assessments:
        if assessment.pk in submitted_ids:
            continue
        session = assessment.session
        tasks.append(dict(assessment_id=str(assessment.pk), title=assessment.title, kind=assessment.kind,
            mode=assessment.mode, due_at=assessment.due_at, is_overdue=now >= assessment.due_at,
            due_soon=now < assessment.due_at <= now + timedelta(days=7),
            status='DRAFT' if assessment.pk in draft_ids else 'NOT_SUBMITTED',
            course_title=session.classroom.course.title, classroom_name=session.classroom.name,
            target={**session_target(session), 'assessment_id': str(assessment.pk)}))
    tasks.sort(key=lambda item: (item['is_overdue'], item['due_at'] if not item['is_overdue'] else -item['due_at'].timestamp()))

    visible = [a for a in attempts if a.status == 'SUBMITTED' and
        (a.assessment.results_published or a.grade_published) and (a.score is not None or a.feedback)]
    assessment_by_attempt = {str(a.pk): a.assessment_id for a in visible}
    fully_published = {str(a.assessment_id): a.assessment_id for a in visible if a.assessment.results_published}
    notices_by_assessment = {}
    for notice in Notification.objects.filter(
            Q(kind='GRADE_PUBLISHED', context__attempt_id__in=list(assessment_by_attempt)) |
            Q(kind='RESULTS_PUBLISHED', context__assessment_id__in=list(fully_published)),
            recipient=actor).only('id', 'kind', 'context', 'read_at'):
        assessment_id = (assessment_by_attempt[notice.context['attempt_id']] if notice.kind == 'GRADE_PUBLISHED'
            else fully_published[notice.context['assessment_id']])
        notices_by_assessment.setdefault(assessment_id, []).append(notice)
    unread_assessments = set()
    results = []
    seen_assessments = set()
    for attempt in visible:
        notices = notices_by_assessment.get(attempt.assessment_id, [])
        unread = [n for n in notices if n.read_at is None]
        if unread:
            unread_assessments.add(attempt.assessment_id)
        if attempt.assessment_id in seen_assessments:
            continue
        seen_assessments.add(attempt.assessment_id)
        assessment = attempt.assessment
        results.append(dict(attempt_id=str(attempt.pk), assessment_id=str(assessment.pk), title=assessment.title,
            score=float(attempt.score) if attempt.score is not None else None, feedback=attempt.feedback,
            number=attempt.number, updated_at=attempt.result_at, classroom_name=assessment.session.classroom.name,
            unread=bool(unread), notification_ids=[str(n.pk) for n in unread],
            target={**session_target(assessment.session), 'assessment_id': str(assessment.pk), 'attempt_id': str(attempt.pk)}))

    teachers = {m.course_id: m.user.full_name or m.user.username for m in CourseMember.objects.filter(
        course_id__in=[e.classroom.course_id for e in enrollments], role='OWNER', status='ACTIVE').select_related('user')}
    classrooms = []
    for enrollment in enrollments:
        room = enrollment.classroom
        progress = bulk_enrollment_progress([enrollment], room.pk)[enrollment.pk]
        complete = progress['has_activities'] and progress['completed_activities'] == progress['total_activities']
        classrooms.append(dict(classroom_id=str(room.pk), classroom_name=room.name, course_id=str(room.course_id),
            course_title=room.course.title, teacher_name=teachers.get(room.course_id, ''), progress=progress,
            completed=complete, target=dict(course_id=str(room.course_id), classroom_id=str(room.pk), classroom_name=room.name,
                classroom_tab='sessions')))

    visit = StudentStudyVisit.objects.filter(student=actor).first()
    recent = next((s for s in sessions if visit and s.pk == visit.session_id), None)
    candidate = recent or (sessions[0] if sessions else None)
    continue_learning = None
    if candidate:
        classroom = next(row for row in classrooms if row['classroom_id'] == str(candidate.classroom_id))
        continue_learning = dict(session_id=str(candidate.pk), title=candidate.title or 'Buổi học chưa đặt tên',
            classroom_name=candidate.classroom.name, course_title=candidate.classroom.course.title,
            last_opened_at=visit.opened_at if recent else None, progress=classroom['progress'], target=session_target(candidate))
    results.sort(key=lambda item: (not item['unread'], -item['updated_at'].timestamp()))
    study_options = []
    for document in KnowledgeDocument.objects.filter(session_id__in=[s.pk for s in sessions],
            removed_at__isnull=True, is_published=True, published_version__isnull=False,
            published_version__removed_at__isnull=True).select_related('session__classroom__course').order_by('title', 'id'):
        if document.course_id != document.session.classroom.course_id:
            continue
        study_options.append(dict(document_id=str(document.pk), title=document.title,
            classroom_name=document.session.classroom.name,
            target={**session_target(document.session), 'document_id': str(document.pk), 'assistant': True}))
    return dict(as_of=now, stats=dict(active_classes=sum(not c['completed'] for c in classrooms), tasks=len(tasks),
        due_soon=sum(item['due_soon'] for item in tasks),
        new_results=len(unread_assessments)), continue_learning=continue_learning, classrooms=classrooms,
        tasks=tasks, results=results[:5], study_options=study_options)
