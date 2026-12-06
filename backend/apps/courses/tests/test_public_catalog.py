from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import AccessPolicy, Classroom, Course, CourseMember
from common.testing import approved_teacher


class PublicCatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = approved_teacher(
            get_user_model().objects.create_user(
                'catalog_teacher',
                email='teacher@example.com',
                full_name='TS. Nguyễn Minh Khoa',
                role='TEACHER',
            )
        )
        cls.student = get_user_model().objects.create_user(
            'catalog_student',
            email='student@example.com',
            full_name='Nguyễn Thảo Vy',
            role='STUDENT',
        )
        cls.public = cls.course('Kiến trúc CPU', 'PUBLISHED', 'PUBLIC', description='Tìm hiểu pipeline và bộ nhớ đệm')
        cls.open_room = Classroom.objects.create(
            course=cls.public,
            name='Lớp CPU K68',
            visibility='PUBLIC',
            is_join_enabled=True,
            require_approval=False,
        )
        cls.approval_room = Classroom.objects.create(
            course=cls.public,
            name='Lớp CPU nâng cao',
            visibility='PUBLIC',
            is_join_enabled=True,
            require_approval=True,
        )
        cls.closed_room = Classroom.objects.create(
            course=cls.public,
            name='Lớp CPU đã đóng',
            visibility='PUBLIC',
            is_join_enabled=False,
            require_approval=False,
        )
        cls.private_room = Classroom.objects.create(
            course=cls.public,
            name='Lớp CPU nội bộ',
            visibility='PRIVATE',
            is_join_enabled=True,
            require_approval=False,
        )
        cls.removed_room = Classroom.objects.create(
            course=cls.public,
            name='Lớp CPU đã gỡ',
            visibility='PUBLIC',
            is_join_enabled=True,
            removed_at=timezone.now(),
        )
        cls.private = cls.course('Private sentinel', 'PUBLISHED', 'PRIVATE')
        cls.private_course_room = Classroom.objects.create(
            course=cls.private,
            name='Lớp khóa riêng',
            visibility='PUBLIC',
            is_join_enabled=True,
            require_approval=False,
        )
        cls.draft = cls.course('Draft sentinel', 'DRAFT', 'PUBLIC')
        cls.archived = cls.course('Archived sentinel', 'ARCHIVED', 'PUBLIC')
        cls.no_policy = Course.objects.create(title='No policy', status='PUBLISHED')

    @classmethod
    def course(cls, title, status, visibility, description='Giới thiệu khóa học'):
        course = Course.objects.create(
            title=title,
            status=status,
            description=description,
            published_at=timezone.now() if status == 'PUBLISHED' else None,
        )
        AccessPolicy.objects.create(course=course, visibility=visibility)
        CourseMember.objects.create(course=course, user=cls.teacher, role='OWNER')
        return course

    def setUp(self):
        self.client = APIClient()

    def test_guest_only_receives_explicitly_public_published_introductions(self):
        response = self.client.get('/api/courses/public/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        row = response.data['results'][0]
        self.assertEqual(row['id'], str(self.public.pk))
        self.assertEqual(row['title'], self.public.title)
        self.assertEqual(row['description'], self.public.description)
        self.assertEqual(row['teacher_name'], 'TS. Nguyễn Minh Khoa')
        self.assertEqual(row['open_classroom_count'], 2)
        self.assertTrue(row['has_approval_classroom'])
        self.assertIsNotNone(row['published_at'])
        self.assertEqual(len(row['public_classrooms']), 2)
        self.assertNotIn('class_code', str(response.data))
        self.assertNotIn(self.open_room.class_code, str(response.data))
        self.assertNotIn('teacher@example.com', str(response.data))

    def test_search_matches_title_description_or_open_public_classroom_name(self):
        for index in range(6):
            self.course(f'Mạng máy tính {index}', 'PUBLISHED', 'PUBLIC', description='Giao thức TCP/IP')
        by_description = self.client.get('/api/courses/public/', {'q': 'pipeline'})
        self.assertEqual(by_description.status_code, 200)
        self.assertEqual(by_description.data['count'], 1)
        self.assertEqual(by_description.data['results'][0]['id'], str(self.public.pk))

        by_room = self.client.get('/api/courses/public/', {'q': 'K68'})
        self.assertEqual(by_room.status_code, 200)
        self.assertEqual(by_room.data['count'], 1)
        self.assertEqual(by_room.data['results'][0]['id'], str(self.public.pk))

        by_private_room = self.client.get('/api/courses/public/', {'q': 'nội bộ'})
        self.assertEqual(by_private_room.status_code, 200)
        self.assertEqual(by_private_room.data['count'], 0)

        compact = self.client.get('/api/courses/public/', {'q': 'Mạng', 'page_size': 5})
        self.assertEqual(compact.status_code, 200)
        self.assertEqual(compact.data['count'], 6)
        self.assertEqual(len(compact.data['results']), 5)
        self.assertIsNotNone(compact.data['next'])

    def test_detail_only_exposes_open_public_classroom_summaries_without_class_codes(self):
        response = self.client.get(f'/api/courses/public/{self.public.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['teacher_name'], 'TS. Nguyễn Minh Khoa')
        self.assertEqual(response.data['open_classroom_count'], 2)
        self.assertTrue(response.data['has_approval_classroom'])
        self.assertEqual(response.data['public_classrooms'], [
            {'id': str(self.open_room.pk), 'name': 'Lớp CPU K68', 'require_approval': False, 'is_join_enabled': True},
            {'id': str(self.approval_room.pk), 'name': 'Lớp CPU nâng cao', 'require_approval': True, 'is_join_enabled': True},
        ])
        serialized = str(response.data)
        self.assertNotIn(self.open_room.class_code, serialized)
        self.assertNotIn(self.approval_room.class_code, serialized)
        self.assertNotIn('Lớp CPU nội bộ', serialized)
        self.assertNotIn('Lớp CPU đã đóng', serialized)
        self.assertNotIn('Lớp CPU đã gỡ', serialized)

    def test_student_can_join_open_public_classroom_and_request_approval_classroom(self):
        open_url = f'/api/courses/public/{self.public.pk}/classrooms/{self.open_room.pk}/join/'
        approval_url = f'/api/courses/public/{self.public.pk}/classrooms/{self.approval_room.pk}/join/'

        # Guest rejected
        self.assertEqual(self.client.post(open_url, {}, format='json').status_code, 401)

        # Teacher rejected
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.post(open_url, {}, format='json').status_code, 403)

        # Student joins open public classroom directly
        self.client.force_authenticate(self.student)
        joined = self.client.post(open_url, {}, format='json')
        self.assertEqual(joined.status_code, 201)
        self.assertEqual(joined.data['status'], 'ENROLLED')
        self.assertEqual(str(joined.data['enrollment']['classroom_id']), str(self.open_room.pk))

        # Idempotent repeat returns 200
        repeat = self.client.post(open_url, {}, format='json')
        self.assertEqual(repeat.status_code, 200)
        self.assertEqual(repeat.data['status'], 'ENROLLED')

        # Student submits join request for approval-required public classroom
        requested = self.client.post(approval_url, {'message': 'Em xin vào lớp nâng cao'}, format='json')
        self.assertEqual(requested.status_code, 201)
        self.assertEqual(requested.data['status'], 'PENDING')
        self.assertEqual(str(requested.data['join_request']['classroom_id']), str(self.approval_room.pk))

    def test_student_cannot_join_private_closed_removed_or_private_course_classrooms_via_public_join(self):
        self.client.force_authenticate(self.student)
        for course, room in (
            (self.public, self.private_room),
            (self.public, self.closed_room),
            (self.public, self.removed_room),
            (self.private, self.private_course_room),
        ):
            url = f'/api/courses/public/{course.pk}/classrooms/{room.pk}/join/'
            self.assertEqual(self.client.post(url, {}, format='json').status_code, 404)

    def test_search_and_detail_do_not_expose_private_or_unpublished_courses(self):
        response = self.client.get('/api/courses/public/', {'q': 'CPU'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(self.client.get('/api/courses/public/', {'q': 'sentinel'}).data['count'], 0)
        self.assertEqual(self.client.get(f'/api/courses/public/{self.public.pk}/').status_code, 200)
        for course in (self.private, self.draft, self.archived, self.no_policy):
            self.assertEqual(self.client.get(f'/api/courses/public/{course.pk}/').status_code, 404)

    def test_revoking_public_visibility_immediately_removes_introduction(self):
        AccessPolicy.objects.filter(course=self.public).update(visibility='PRIVATE')
        self.assertEqual(self.client.get('/api/courses/public/').data['count'], 0)
        self.assertEqual(self.client.get(f'/api/courses/public/{self.public.pk}/').status_code, 404)

    def test_catalog_is_read_only_and_does_not_grant_learning_access(self):
        self.assertEqual(self.client.post('/api/courses/public/', {}, format='json').status_code, 405)
        self.assertEqual(self.client.get('/api/courses/').status_code, 401)
        self.assertEqual(self.client.get(f'/api/courses/{self.public.pk}/').status_code, 401)
        self.assertEqual(self.client.get(f'/api/courses/{self.public.pk}/documents/').status_code, 401)
        self.assertEqual(self.client.post('/api/ai/chat/', {}, format='json').status_code, 401)

    def test_search_rejects_excessively_long_input(self):
        self.assertEqual(self.client.get('/api/courses/public/', {'q': 'x' * 121}).status_code, 400)
