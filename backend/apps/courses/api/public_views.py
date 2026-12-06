"""Public introductions only. Learning resources keep their existing access checks."""
from django.db.models import Count, Exists, F, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Coalesce, NullIf
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny

from apps.courses.models import AccessPolicy, Classroom, Course, CourseMember


class PublicCoursePagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = 'page_size'
    max_page_size = 20


class PublicClassroomSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Classroom
        fields = ('id', 'name', 'require_approval', 'is_join_enabled')
        read_only_fields = fields


class PublicCourseSerializer(serializers.ModelSerializer):
    teacher_name = serializers.CharField(read_only=True)
    open_classroom_count = serializers.IntegerField(read_only=True)
    has_approval_classroom = serializers.BooleanField(read_only=True)
    public_classrooms = PublicClassroomSummarySerializer(many=True, read_only=True)

    class Meta:
        model = Course
        fields = (
            'id',
            'title',
            'description',
            'teacher_name',
            'published_at',
            'open_classroom_count',
            'has_approval_classroom',
            'public_classrooms',
        )
        read_only_fields = fields


def public_courses():
    owner_name = Subquery(
        CourseMember.objects.filter(
            course_id=OuterRef('pk'),
            role=CourseMember.Role.OWNER,
            status=CourseMember.Status.ACTIVE,
            user__is_active=True,
        ).annotate(
            display_name=Coalesce(NullIf(F('user__full_name'), Value('')), F('user__username'))
        ).values('display_name')[:1]
    )
    open_public_classrooms = Classroom.objects.filter(
        course_id=OuterRef('pk'),
        visibility=AccessPolicy.Visibility.PUBLIC,
        is_join_enabled=True,
    )
    return Course.objects.filter(
        status=Course.Status.PUBLISHED,
        access_policy__visibility=AccessPolicy.Visibility.PUBLIC,
    ).only('id', 'title', 'description', 'published_at').annotate(
        teacher_name=Coalesce(owner_name, Value('')),
        open_classroom_count=Count(
            'classrooms',
            filter=Q(
                classrooms__removed_at__isnull=True,
                classrooms__visibility=AccessPolicy.Visibility.PUBLIC,
                classrooms__is_join_enabled=True,
            ),
            distinct=True,
        ),
        has_approval_classroom=Exists(open_public_classrooms.filter(require_approval=True)),
    ).prefetch_related(
        Prefetch(
            'classrooms',
            queryset=Classroom.objects.filter(
                visibility=AccessPolicy.Visibility.PUBLIC,
                is_join_enabled=True,
            ).only('id', 'course_id', 'name', 'require_approval', 'is_join_enabled').order_by('created_at', 'id'),
            to_attr='public_classrooms',
        )
    ).order_by('-published_at', 'id')


@extend_schema(tags=['Courses'], summary='Tìm giới thiệu khóa học công khai', auth=[])
@method_decorator(never_cache, name='dispatch')
class PublicCourseListView(ListAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = PublicCourseSerializer
    pagination_class = PublicCoursePagination

    def get_queryset(self):
        query = self.request.query_params.get('q', '').strip()
        if len(query) > 120:
            raise serializers.ValidationError({'q': 'Từ khóa tối đa 120 ký tự.'})
        courses = public_courses()
        if not query:
            return courses
        return courses.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(
                classrooms__name__icontains=query,
                classrooms__removed_at__isnull=True,
                classrooms__visibility=AccessPolicy.Visibility.PUBLIC,
                classrooms__is_join_enabled=True,
            )
        ).distinct()


@extend_schema(tags=['Courses'], summary='Xem giới thiệu khóa học công khai', auth=[])
@method_decorator(never_cache, name='dispatch')
class PublicCourseDetailView(RetrieveAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = PublicCourseSerializer
    lookup_url_kwarg = 'course_id'

    def get_queryset(self):
        return public_courses()
