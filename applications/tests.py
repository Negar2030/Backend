import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.authtoken.models import Token

from applications.models import MembershipRequest
from projects.models import Project, ProjectMember
from users.models import Profile, ProfileSkill

User = get_user_model()


class MembershipRequestTests(TestCase):
    def setUp(self):
        self.skill = ProfileSkill.objects.create(name="Python")

        self.creator = User.objects.create_user(
            username="project_creator",
            email="creator@example.com",
            password="password123",
        )
        self.creator_profile = Profile.objects.create(
            user=self.creator,
            name="Project Creator",
            job_title="Tech Lead",
        )
        self.creator_profile.skills.add(self.skill)

        self.applicant = User.objects.create_user(
            username="applicant_user",
            email="applicant@example.com",
            password="password123",
        )
        self.applicant_profile = Profile.objects.create(
            user=self.applicant,
            name="Applicant User",
            job_title="Backend Developer",
        )
        self.applicant_profile.skills.add(self.skill)

        self.other_user = User.objects.create_user(
            username="random_user",
            email="random@example.com",
            password="password123",
        )
        self.other_profile = Profile.objects.create(
            user=self.other_user,
            name="Random User",
            job_title="Developer",
        )
        self.other_profile.skills.add(self.skill)

        self.incomplete_user = User.objects.create_user(
            username="incomplete_user",
            email="incomplete@example.com",
            password="password123",
        )

        self.project = Project.objects.create(
            title="AI Collaboration Platform",
            goal="Build a platform for university students",
            description="Matching students with projects",
            creator=self.creator,
            capacity=2,
            status=Project.STATUS_OPEN,
        )

        self.creator_token = Token.objects.create(user=self.creator)
        self.applicant_token = Token.objects.create(user=self.applicant)
        self.other_token = Token.objects.create(user=self.other_user)
        self.incomplete_token = Token.objects.create(user=self.incomplete_user)

        self.client = APIClient()

    def test_submit_membership_request_requires_complete_profile(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.incomplete_token.key}")
        payload = {
            "project": str(self.project.public_id),
            "message": "Trying without a profile.",
        }
        response = self.client.post("/api/applications/requests/", payload, format="json")
        self.assertEqual(response.status_code, 403)

    def test_submit_membership_request_success(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.applicant_token.key}")
        payload = {
            "project": str(self.project.public_id),
            "message": "I would love to contribute with Python and Django.",
        }
        response = self.client.post("/api/applications/requests/", payload, format="json")

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["project"], str(self.project.public_id))
        self.assertEqual(data["status"], "pending")
        self.assertEqual(data["applicant_username"], "applicant_user")
        self.assertTrue(MembershipRequest.objects.filter(project=self.project, user=self.applicant).exists())

    def test_creator_cannot_apply_to_own_project(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.creator_token.key}")
        payload = {"project": str(self.project.public_id), "message": "Applying to my own project"}
        response = self.client.post("/api/applications/requests/", payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("You cannot apply to your own project.", str(response.json()))

    def test_cannot_apply_to_closed_project(self):
        self.project.status = Project.STATUS_CLOSED
        self.project.save()

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.applicant_token.key}")
        payload = {"project": str(self.project.public_id), "message": "Applying to closed project"}
        response = self.client.post("/api/applications/requests/", payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("This project is closed.", str(response.json()))

    def test_cannot_apply_if_already_member(self):
        ProjectMember.objects.create(project=self.project, user=self.applicant)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.applicant_token.key}")
        payload = {"project": str(self.project.public_id), "message": "Applying again"}
        response = self.client.post("/api/applications/requests/", payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("You are already a member of this project.", str(response.json()))

    def test_cannot_submit_duplicate_pending_request(self):
        MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            status=MembershipRequest.STATUS_PENDING,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.applicant_token.key}")
        payload = {"project": str(self.project.public_id), "message": "Second request"}
        response = self.client.post("/api/applications/requests/", payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("You already have a pending request for this project.", str(response.json()))

    def test_cannot_apply_when_capacity_full(self):
        self.project.capacity = 1
        self.project.save()
        ProjectMember.objects.create(project=self.project, user=self.other_user)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.applicant_token.key}")
        payload = {"project": str(self.project.public_id), "message": "Applying to full project"}
        response = self.client.post("/api/applications/requests/", payload, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("This project has reached its capacity.", str(response.json()))

    def test_creator_can_accept_request_with_response_message(self):
        req = MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            message="Please accept me",
            status=MembershipRequest.STATUS_PENDING,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.creator_token.key}")
        response = self.client.patch(
            f"/api/applications/requests/{req.public_id}/",
            {"status": "accepted", "response_message": "Welcome to our engineering team!"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        req.refresh_from_db()
        self.assertEqual(req.status, MembershipRequest.STATUS_ACCEPTED)
        self.assertEqual(req.response_message, "Welcome to our engineering team!")
        self.assertTrue(ProjectMember.objects.filter(project=self.project, user=self.applicant).exists())

    def test_creator_can_reject_request_with_response_message(self):
        req = MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            message="Please accept me",
            status=MembershipRequest.STATUS_PENDING,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.creator_token.key}")
        response = self.client.patch(
            f"/api/applications/requests/{req.public_id}/",
            {"status": "rejected", "response_message": "Currently looking for senior members."},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        req.refresh_from_db()
        self.assertEqual(req.status, MembershipRequest.STATUS_REJECTED)
        self.assertEqual(req.response_message, "Currently looking for senior members.")
        self.assertFalse(ProjectMember.objects.filter(project=self.project, user=self.applicant).exists())

    def test_project_automatically_closes_when_capacity_reached(self):
        self.project.capacity = 1
        self.project.save()

        req = MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            status=MembershipRequest.STATUS_PENDING,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.creator_token.key}")
        response = self.client.patch(
            f"/api/applications/requests/{req.public_id}/",
            {"status": "accepted"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, Project.STATUS_CLOSED)

    def test_applicant_cannot_accept_own_request(self):
        req = MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            status=MembershipRequest.STATUS_PENDING,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.applicant_token.key}")
        response = self.client.patch(
            f"/api/applications/requests/{req.public_id}/",
            {"status": "accepted"},
            format="json",
        )

        self.assertIn(response.status_code, [400, 403, 404])

    def test_cannot_update_already_finalized_request(self):
        req = MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            status=MembershipRequest.STATUS_ACCEPTED,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.creator_token.key}")
        response = self.client.patch(
            f"/api/applications/requests/{req.public_id}/",
            {"status": "rejected"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_applicant_can_withdraw_pending_request(self):
        req = MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            status=MembershipRequest.STATUS_PENDING,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.applicant_token.key}")
        response = self.client.delete(f"/api/applications/requests/{req.public_id}/cancel/")

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assertFalse(MembershipRequest.objects.filter(id=req.id).exists())

    def test_applicant_cannot_withdraw_accepted_request(self):
        req = MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            status=MembershipRequest.STATUS_ACCEPTED,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.applicant_token.key}")
        response = self.client.delete(f"/api/applications/requests/{req.public_id}/cancel/")

        self.assertEqual(response.status_code, 404)
        self.assertTrue(MembershipRequest.objects.filter(id=req.id).exists())

    def test_creator_cannot_delete_request(self):
        req = MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            status=MembershipRequest.STATUS_PENDING,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.creator_token.key}")
        response = self.client.delete(f"/api/applications/requests/{req.public_id}/cancel/")

        self.assertEqual(response.status_code, 404)

    def test_membership_stats_endpoint(self):
        MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            status=MembershipRequest.STATUS_PENDING,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.creator_token.key}")
        response = self.client.get("/api/applications/requests/stats/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("sent", data)
        self.assertIn("received", data)
        self.assertEqual(data["received"]["pending"], 1)

    def test_list_incoming_requests_search_and_ordering(self):
        MembershipRequest.objects.create(
            project=self.project,
            user=self.applicant,
            message="Unique searchable note",
            status=MembershipRequest.STATUS_PENDING,
        )

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.creator_token.key}")
        response = self.client.get("/api/applications/requests/incoming/?search=searchable")

        self.assertEqual(response.status_code, 200)
        results = response.json().get("results", response.json())
        self.assertEqual(len(results), 1)

    def test_creator_can_remove_project_member_and_reopen_project(self):
        self.project.capacity = 1
        self.project.status = Project.STATUS_CLOSED
        self.project.save()

        member = ProjectMember.objects.create(project=self.project, user=self.applicant)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.creator_token.key}")
        response = self.client.delete(
            f"/api/projects/{self.project.public_id}/members/{self.applicant_profile.public_id}/"
        )

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assertFalse(ProjectMember.objects.filter(id=member.id).exists())

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, Project.STATUS_OPEN)

    def test_member_can_voluntarily_leave_project(self):
        member = ProjectMember.objects.create(project=self.project, user=self.applicant)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.applicant_token.key}")
        response = self.client.delete(
            f"/api/projects/{self.project.public_id}/members/{self.applicant_profile.public_id}/"
        )

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assertFalse(ProjectMember.objects.filter(id=member.id).exists())

    def test_unauthorized_user_cannot_remove_member(self):
        ProjectMember.objects.create(project=self.project, user=self.applicant)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.other_token.key}")
        response = self.client.delete(
            f"/api/projects/{self.project.public_id}/members/{self.applicant_profile.public_id}/"
        )

        self.assertEqual(response.status_code, 403)

    def test_project_members_list_view(self):
        ProjectMember.objects.create(project=self.project, user=self.applicant)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.applicant_token.key}")
        response = self.client.get(f"/api/projects/{self.project.public_id}/members/")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["user"]["username"], "applicant_user")


class MembershipRequestSentListTests(TestCase):
    """
    Tests for GET /api/applications/requests/sent/ (BE-A-S3-02).
    """

    sent_url = "/api/applications/requests/sent/"

    def setUp(self):
        self.creator_alpha = User.objects.create_user(
            username="alpha_creator",
            email="alpha_creator@example.com",
            password="password123",
        )
        Profile.objects.create(
            user=self.creator_alpha,
            name="Alpha Creator",
            job_title="Tech Lead",
        )

        self.creator_beta = User.objects.create_user(
            username="beta_creator",
            email="beta_creator@example.com",
            password="password123",
        )
        Profile.objects.create(
            user=self.creator_beta,
            name="Beta Creator",
            job_title="Product Owner",
        )
        self.creator_alpha_token = Token.objects.create(user=self.creator_alpha)
        self.creator_beta_token = Token.objects.create(user=self.creator_beta)

        self.applicant, self.applicant_token = self._create_user(
            "sent_applicant", "Sent Applicant"
        )
        self.other, self.other_token = self._create_user(
            "other_applicant", "Other Applicant"
        )
        self.empty_user, self.empty_token = self._create_user(
            "empty_applicant", "Empty Applicant"
        )
        self.pager, self.pager_token = self._create_user(
            "pager_applicant", "Pager Applicant"
        )

        # No profile on purpose: applicant_public_id must serialise as null.
        self.no_profile_user = User.objects.create_user(
            username="no_profile_user",
            email="no_profile_user@example.com",
            password="password123",
        )
        self.no_profile_token = Token.objects.create(user=self.no_profile_user)

        self.project_one = Project.objects.create(
            title="Python Platform",
            goal="Build a Python collaboration platform",
            description="Backend focused project",
            creator=self.creator_alpha,
            capacity=5,
            status=Project.STATUS_OPEN,
        )
        self.project_two = Project.objects.create(
            title="Django Dashboard",
            goal="Build an admin dashboard",
            description="Frontend and backend work",
            creator=self.creator_beta,
            capacity=5,
            status=Project.STATUS_OPEN,
        )
        self.project_three = Project.objects.create(
            title="Machine Learning Lab",
            goal="Research applied machine learning",
            description="Research project",
            creator=self.creator_beta,
            capacity=5,
            status=Project.STATUS_OPEN,
        )

        self.pending_request = MembershipRequest.objects.create(
            project=self.project_one,
            user=self.applicant,
            status=MembershipRequest.STATUS_PENDING,
            message="Python backend work",
        )
        self.accepted_request = MembershipRequest.objects.create(
            project=self.project_two,
            user=self.applicant,
            status=MembershipRequest.STATUS_ACCEPTED,
            message="Django APIs",
            response_message="Welcome aboard",
        )
        self.rejected_request = MembershipRequest.objects.create(
            project=self.project_three,
            user=self.applicant,
            status=MembershipRequest.STATUS_REJECTED,
            message="Research help",
            response_message="Not a fit",
        )
        self.other_request = MembershipRequest.objects.create(
            project=self.project_one,
            user=self.other,
            status=MembershipRequest.STATUS_PENDING,
            message="Other python request",
        )

        # Deterministic creation order for ordering assertions.
        now = timezone.now()
        MembershipRequest.objects.filter(pk=self.pending_request.pk).update(
            created_at=now - timedelta(minutes=3)
        )
        MembershipRequest.objects.filter(pk=self.accepted_request.pk).update(
            created_at=now - timedelta(minutes=2)
        )
        MembershipRequest.objects.filter(pk=self.rejected_request.pk).update(
            created_at=now - timedelta(minutes=1)
        )

        self.client = APIClient()

    def _create_user(self, username, name):
        user = User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="password123",
        )
        Profile.objects.create(user=user, name=name, job_title="Developer")
        return user, Token.objects.create(user=user)

    def _authenticate(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def _get_sent(self, query=""):
        return self.client.get(f"{self.sent_url}{query}")

    def _result_ids(self, response):
        return [item["public_id"] for item in response.json()["results"]]

    def _create_bulk_sent_requests(self, count):
        projects = Project.objects.bulk_create([
            Project(
                title=f"Pagination Project {index:03d}",
                goal="Pagination goal",
                creator=self.creator_alpha,
                capacity=5,
                status=Project.STATUS_OPEN,
            )
            for index in range(count)
        ])
        MembershipRequest.objects.bulk_create([
            MembershipRequest(
                project=project,
                user=self.pager,
                status=MembershipRequest.STATUS_PENDING,
            )
            for project in projects
        ])

    # A. Authentication ---------------------------------------------------

    def test_requires_authentication(self):
        response = self.client.get(self.sent_url)

        self.assertEqual(response.status_code, 401)

    def test_authenticated_user_can_access_endpoint(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent()

        self.assertEqual(response.status_code, 200)

    # B. User isolation ---------------------------------------------------

    def test_returns_only_current_users_sent_requests(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent()

        data = response.json()
        self.assertEqual(data["count"], 3)
        self.assertEqual(
            set(self._result_ids(response)),
            {
                str(self.pending_request.public_id),
                str(self.accepted_request.public_id),
                str(self.rejected_request.public_id),
            },
        )
        self.assertNotIn(str(self.other_request.public_id), self._result_ids(response))

    def test_project_filter_does_not_leak_other_users_requests(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent(f"?project={self.project_one.public_id}")

        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(
            self._result_ids(response),
            [str(self.pending_request.public_id)],
        )
        self.assertNotIn(str(self.other_request.public_id), self._result_ids(response))

    def test_creator_does_not_see_requests_received(self):
        self._authenticate(self.creator_alpha_token)

        response = self._get_sent()

        self.assertEqual(response.json()["count"], 0)

    def test_user_without_sent_requests_gets_empty_list(self):
        self._authenticate(self.empty_token)

        response = self._get_sent()

        data = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data["count"], 0)
        self.assertEqual(data["results"], [])

    # C. Request listing --------------------------------------------------

    def test_all_sent_requests_are_returned(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent()

        self.assertEqual(len(response.json()["results"]), 3)

    def test_statuses_are_serialized_correctly(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent()

        statuses = {
            item["public_id"]: item["status"]
            for item in response.json()["results"]
        }
        self.assertEqual(
            statuses[str(self.pending_request.public_id)], "pending"
        )
        self.assertEqual(
            statuses[str(self.accepted_request.public_id)], "accepted"
        )
        self.assertEqual(
            statuses[str(self.rejected_request.public_id)], "rejected"
        )

    def test_latest_status_and_response_message_after_accept(self):
        self._authenticate(self.creator_alpha_token)
        update_response = self.client.patch(
            f"/api/applications/requests/{self.pending_request.public_id}/",
            {"status": "accepted", "response_message": "Welcome to the team"},
            content_type="application/json",
        )
        self.assertEqual(update_response.status_code, 200)

        self._authenticate(self.applicant_token)
        response = self._get_sent(f"?project={self.project_one.public_id}")

        item = response.json()["results"][0]
        self.assertEqual(item["status"], "accepted")
        self.assertEqual(item["response_message"], "Welcome to the team")

    # D. Filtering --------------------------------------------------------

    def test_filter_by_status(self):
        self._authenticate(self.applicant_token)

        expectations = {
            "pending": self.pending_request,
            "accepted": self.accepted_request,
            "rejected": self.rejected_request,
        }

        for status_value, request_obj in expectations.items():
            with self.subTest(status=status_value):
                response = self._get_sent(f"?status={status_value}")
                data = response.json()

                self.assertEqual(data["count"], 1)
                self.assertEqual(
                    self._result_ids(response),
                    [str(request_obj.public_id)],
                )
                self.assertEqual(data["results"][0]["status"], status_value)

    def test_combined_status_and_project_filter(self):
        self._authenticate(self.applicant_token)

        matching = self._get_sent(
            f"?status=accepted&project={self.project_two.public_id}"
        )
        self.assertEqual(matching.json()["count"], 1)

        non_matching = self._get_sent(
            f"?status=pending&project={self.project_two.public_id}"
        )
        self.assertEqual(non_matching.json()["count"], 0)

    def test_invalid_status_filter_returns_400(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent("?status=unknown")

        self.assertEqual(response.status_code, 400)
        self.assertIn("status", response.json())

    def test_invalid_project_id_returns_400(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent("?project=not-a-uuid")

        self.assertEqual(response.status_code, 400)
        self.assertIn("project", response.json())

    def test_unknown_project_id_returns_empty_list(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent(f"?project={uuid.uuid4()}")

        data = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data["count"], 0)

    # E. Search and ordering ----------------------------------------------

    def test_search_by_project_title(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent("?search=Django")

        self.assertEqual(
            self._result_ids(response),
            [str(self.accepted_request.public_id)],
        )

    def test_search_by_project_creator_username(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent("?search=beta_creator")

        self.assertEqual(
            set(self._result_ids(response)),
            {
                str(self.accepted_request.public_id),
                str(self.rejected_request.public_id),
            },
        )

    def test_search_by_request_message(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent("?search=Research")

        self.assertEqual(
            self._result_ids(response),
            [str(self.rejected_request.public_id)],
        )

    def test_ordering_by_created_at(self):
        self._authenticate(self.applicant_token)
        expected_ascending = [
            str(self.pending_request.public_id),
            str(self.accepted_request.public_id),
            str(self.rejected_request.public_id),
        ]

        ascending = self._get_sent("?ordering=created_at")
        descending = self._get_sent("?ordering=-created_at")

        self.assertEqual(self._result_ids(ascending), expected_ascending)
        self.assertEqual(
            self._result_ids(descending),
            list(reversed(expected_ascending)),
        )

    def test_ordering_by_project_title(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent("?ordering=project__title")

        self.assertEqual(
            [item["project_title"] for item in response.json()["results"]],
            ["Django Dashboard", "Machine Learning Lab", "Python Platform"],
        )

    def test_ordering_returns_no_duplicate_rows(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent("?ordering=status")

        ids = self._result_ids(response)
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(set(ids)), 3)

    # F. Pagination -------------------------------------------------------

    def test_pagination_defaults_to_ten_items_per_page(self):
        self._create_bulk_sent_requests(12)
        self._authenticate(self.pager_token)

        first_page = self._get_sent()
        data = first_page.json()

        self.assertEqual(data["count"], 12)
        self.assertEqual(len(data["results"]), 10)
        self.assertIsNotNone(data["next"])
        self.assertIsNone(data["previous"])

        second_page = self._get_sent("?page=2").json()
        self.assertEqual(len(second_page["results"]), 2)
        self.assertIsNotNone(second_page["previous"])

    def test_pagination_custom_page_size(self):
        self._create_bulk_sent_requests(12)
        self._authenticate(self.pager_token)

        first_page = self._get_sent("?page_size=5").json()
        second_page = self._get_sent("?page_size=5&page=2").json()
        third_page = self._get_sent("?page_size=5&page=3").json()

        self.assertEqual(len(first_page["results"]), 5)
        self.assertEqual(len(second_page["results"]), 5)
        self.assertEqual(len(third_page["results"]), 2)

    def test_pagination_max_page_size_is_enforced(self):
        self._create_bulk_sent_requests(101)
        self._authenticate(self.pager_token)

        response = self._get_sent("?page_size=1000")

        data = response.json()
        self.assertEqual(data["count"], 101)
        self.assertEqual(len(data["results"]), 100)
        self.assertIsNotNone(data["next"])

    # G. Response validation ----------------------------------------------

    def test_response_structure_and_values(self):
        self._authenticate(self.applicant_token)

        response = self._get_sent(f"?project={self.project_one.public_id}")

        data = response.json()
        self.assertEqual(
            set(data.keys()),
            {"count", "next", "previous", "results"},
        )

        item = data["results"][0]
        self.assertEqual(
            set(item.keys()),
            {
                "public_id",
                "project",
                "project_title",
                "applicant_public_id",
                "applicant_username",
                "status",
                "message",
                "response_message",
                "created_at",
                "updated_at",
            },
        )
        self.assertEqual(item["public_id"], str(self.pending_request.public_id))
        self.assertEqual(item["project"], str(self.project_one.public_id))
        self.assertEqual(item["project_title"], "Python Platform")
        self.assertEqual(
            item["applicant_public_id"],
            str(self.applicant.profile.public_id),
        )
        self.assertEqual(item["applicant_username"], "sent_applicant")
        self.assertEqual(item["status"], "pending")
        self.assertEqual(item["message"], "Python backend work")
        self.assertEqual(item["response_message"], "")
        self.assertIsInstance(item["created_at"], str)
        self.assertIsInstance(item["updated_at"], str)

    def test_applicant_without_profile_has_null_public_id(self):
        project = Project.objects.create(
            title="No Profile Project",
            goal="Goal",
            creator=self.creator_alpha,
            capacity=5,
            status=Project.STATUS_OPEN,
        )
        request_obj = MembershipRequest.objects.create(
            project=project,
            user=self.no_profile_user,
            status=MembershipRequest.STATUS_PENDING,
        )

        self._authenticate(self.no_profile_token)
        response = self._get_sent(f"?project={project.public_id}")

        item = response.json()["results"][0]
        self.assertEqual(item["public_id"], str(request_obj.public_id))
        self.assertIsNone(item["applicant_public_id"])
