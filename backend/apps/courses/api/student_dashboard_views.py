from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema, OpenApiTypes
from rest_framework import serializers
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response

from apps.courses.student_dashboard import student_dashboard, record_visit
from .serializers import StrictRequestSerializer


class VisitInput(StrictRequestSerializer):
    session_id = serializers.UUIDField()


@method_decorator(never_cache, name='dispatch')
class StudentDashboardView(GenericAPIView):
    @extend_schema(tags=['Learning'], summary='Tổng quan học tập cá nhân', responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(student_dashboard(request.user))


class StudentStudyVisitView(GenericAPIView):
    serializer_class = VisitInput

    @extend_schema(tags=['Learning'], summary='Ghi nhớ buổi học vừa mở', request=VisitInput, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        data = self.get_serializer(data=request.data)
        data.is_valid(raise_exception=True)
        record_visit(request.user, data.validated_data['session_id'])
        return Response({'saved': True})
