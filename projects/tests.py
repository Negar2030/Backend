from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Project, ProjectMember, Skill

User = get_user_model()


class PublicStatsTests(TestCase):
    def test_public_stats_return_real_database_counts(self):
        owner = User.objects.create_user(
            username="stats_owner",
            email="stats_owner@example.com",
            password="StrongPassword123!",
        )
        member = User.objects.create_user(
            username="stats_member",
            email="stats_member@example.com",
            password="StrongPassword123!",
        )
        Skill.objects.create(name="React")
        Skill.objects.create(name="Django")
        p1 = Project.objects.create(
            title="Open App",
            goal="Goal",
            creator=owner,
            capacity=3,
            status=Project.STATUS_OPEN,
            project_type=Project.PROJECT_TYPE_STARTUP,
        )
        Project.objects.create(
            title="Closed App",
            goal="Goal",
            creator=owner,
            capacity=2,
            status=Project.STATUS_CLOSED,
            project_type=Project.PROJECT_TYPE_RESEARCH,
        )
        ProjectMember.objects.create(project=p1, user=member)

        response = self.client.get("/api/projects/public-stats/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["open_projects"], 1)
        self.assertEqual(data["closed_projects"], 1)
        self.assertEqual(data["total_projects"], 2)
        self.assertEqual(data["total_users"], 2)
        self.assertEqual(data["total_skills"], 2)
        self.assertEqual(data["total_memberships"], 1)
        self.assertEqual(data["project_types"]["startup"], 1)
        self.assertEqual(data["project_types"]["research"], 1)


class ExploreProjectsFilterTests(TestCase):
    def test_explore_filters_by_comma_separated_skills(self):
        creator = User.objects.create_user(
            username="explore_owner",
            email="explore_owner@example.com",
            password="StrongPassword123!",
        )
        react = Skill.objects.create(name="React")
        django = Skill.objects.create(name="Django")
        go_skill = Skill.objects.create(name="Go")

        p_react = Project.objects.create(
            title="React Project",
            goal="Goal",
            creator=creator,
            capacity=2,
            status=Project.STATUS_OPEN,
        )
        p_react.skills.add(react)

        p_django = Project.objects.create(
            title="Django Project",
            goal="Goal",
            creator=creator,
            capacity=2,
            status=Project.STATUS_OPEN,
        )
        p_django.skills.add(django)

        p_go = Project.objects.create(
            title="Go Project",
            goal="Goal",
            creator=creator,
            capacity=2,
            status=Project.STATUS_OPEN,
        )
        p_go.skills.add(go_skill)

        response = self.client.get("/api/projects/explore/", {"skill": "React,Django"})
        self.assertEqual(response.status_code, 200)
        titles = {item["title"] for item in response.json()}
        self.assertEqual(titles, {"React Project", "Django Project"})
