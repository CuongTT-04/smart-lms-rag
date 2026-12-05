import json
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from drf_spectacular.utils import extend_schema
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response
from apps.ai.models import AIUsagePolicy
from apps.ai.operations import limits, _lock
from apps.users.account_administration import require_account_admin, lock_administration, AccountConflict
from .account_views import AccountAdminView, StrictSerializer, action


class QuotaEdit(StrictSerializer):
    hourly_student = serializers.IntegerField(min_value=1,max_value=10000)
    hourly_teacher = serializers.IntegerField(min_value=1,max_value=10000)
    expected_revision = serializers.IntegerField(min_value=0)
    reason = serializers.CharField(max_length=1000,required=False,allow_blank=True)


def snapshot():
    row=AIUsagePolicy.objects.select_related('updated_by').filter(pk=1).first()
    defaults=limits()
    return dict(hourly_student=row.hourly_student if row else defaults['hourly_student'],
        hourly_teacher=row.hourly_teacher if row else defaults['hourly_teacher'],revision=row.revision if row else 0,
        updated_at=row.updated_at if row else None,updated_by=row.updated_by.username if row and row.updated_by else None)


@transaction.atomic
def update_policy(actor, data):
    lock_administration()
    current=require_account_admin(actor,'ai.view_generationevent','ai.change_aiusagepolicy')
    _lock()
    before=snapshot()
    if data['expected_revision'] != before['revision']:
        raise AccountConflict('Hạn mức đã được Admin khác thay đổi. Hãy tải lại trước khi lưu.')
    values={key:data[key] for key in ('hourly_student','hourly_teacher')}
    if all(before[key]==value for key,value in values.items()):
        return before
    row,_=AIUsagePolicy.objects.update_or_create(pk=1,defaults={**values,'revision':before['revision']+1,'updated_by':current})
    LogEntry.objects.create(user=current,content_type=ContentType.objects.get_for_model(AIUsagePolicy),
        object_id=str(row.pk),object_repr='Hạn mức AI',action_flag=CHANGE,change_message=json.dumps(dict(
            action='AI_QUOTA_UPDATED',before={key:before[key] for key in values},after=values,
            revision=row.revision,reason=data.get('reason','')),ensure_ascii=False))
    return snapshot()


class AILimitsView(AccountAdminView):
    @extend_schema(tags=['Administration'],summary='Hạn mức AI học viên và giáo viên',responses=OpenApiTypes.OBJECT)
    def get(self,request):
        action(lambda:require_account_admin(request.user,'ai.view_generationevent'))
        return Response(snapshot())

    @extend_schema(tags=['Administration'],summary='Điều chỉnh hạn mức AI',request=QuotaEdit,responses=OpenApiTypes.OBJECT)
    def patch(self,request):
        self.mutation(request,'ai.view_generationevent','ai.change_aiusagepolicy')
        serializer=QuotaEdit(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(action(lambda:update_policy(request.user,serializer.validated_data)))
