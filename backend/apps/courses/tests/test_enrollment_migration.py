from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


NEW_MIGRATION = "0003_accesspolicy_classroom_enrollment_joinrequest_and_more"


class EnrollmentMigrationTests(TransactionTestCase):
    def test_pricing_removal_preserves_admission_policy_and_rejects_nonfree_data(self):
        previous = [("courses", "0016_documentcompletion")]
        target = [("courses", "0017_remove_course_pricing")]
        executor = MigrationExecutor(connection)
        executor.migrate(previous)
        historical = executor.loader.project_state(previous).apps
        course = historical.get_model("courses", "Course").objects.create(title="Existing class")
        policies = historical.get_model("courses", "AccessPolicy").objects
        policy = policies.create(course=course, access_type="PAID", price=25, require_approval=True)
        try:
            with self.assertRaisesMessage(RuntimeError, "Resolve non-free course policies"):
                MigrationExecutor(connection).migrate(target)
            policy.refresh_from_db()
            self.assertEqual(policy.price, 25)
        finally:
            policies.filter(pk=policy.pk).update(access_type="FREE", price=0)
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
        current = executor.loader.project_state(target).apps.get_model("courses", "AccessPolicy")
        self.assertTrue(current.objects.get(pk=policy.pk, course_id=course.pk).require_approval)

    def test_existing_memberships_are_preserved_and_invitations_retired(self):
        executor = MigrationExecutor(connection)
        executor.migrate([("courses", "0002_single_course_owner")])
        old = executor.loader.project_state([("courses", "0002_single_course_owner")]).apps
        try:
            User = old.get_model("users", "User")
            Course = old.get_model("courses", "Course")
            Member = old.get_model("courses", "CourseMember")
            course = Course.objects.create(title="Existing")
            student = User.objects.create(username="existing_student", role="STUDENT")
            invited = User.objects.create(username="existing_invited", role="STUDENT")
            active = Member.objects.create(course=course, user=student, status="ACTIVE")
            invite = Member.objects.create(course=course, user=invited, status="INVITED")
            executor = MigrationExecutor(connection)
            executor.migrate([("courses", NEW_MIGRATION)])
            state = executor.loader.project_state([("courses", NEW_MIGRATION)]).apps
            Classroom = state.get_model("courses", "Classroom")
            Enrollment = state.get_model("courses", "Enrollment")
            Member = state.get_model("courses", "CourseMember")
            Policy = state.get_model("courses", "AccessPolicy")
            classroom = Classroom.objects.get(course_id=course.pk)
            self.assertEqual(len(classroom.class_code), 12)
            self.assertEqual(Policy.objects.get(course_id=course.pk).access_type, "FREE")
            self.assertEqual(Member.objects.get(pk=active.pk).status, "ACTIVE")
            retired = Member.objects.get(pk=invite.pk)
            self.assertEqual(retired.status, "REMOVED")
            self.assertIsNotNone(retired.removed_at)
            enrolled = Enrollment.objects.get(classroom=classroom, student__user_id=student.pk)
            self.assertEqual(enrolled.status, "ACTIVE")
            self.assertEqual(enrolled.enrolled_at, active.joined_at)
            self.assertEqual(Enrollment.objects.get(student__user_id=invited.pk).status, "WITHDRAWN")
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
