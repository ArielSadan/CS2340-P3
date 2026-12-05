"""Staff tools overview (/manage/), the /manage/<tool>/ short addresses and the staff menu."""
from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse


class StaffToolsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "a@example.org", "pw")
        self.client.force_login(self.admin)

    def test_overview_links_every_existing_tool(self):
        response = self.client.get("/manage/")
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "home/base.html")
        for url in [reverse("knowledge:developer"), reverse("chat:usage"),
                    reverse("admin:chat_querylog_changelist"), reverse("evaluation:dashboard")]:
            self.assertContains(response, f'href="{url}"')

    def test_short_addresses_redirect_to_the_existing_pages(self):
        cases = {
            "/manage/knowledge/": reverse("knowledge:developer"),
            "/manage/usage/": reverse("chat:usage"),
            "/manage/performance/": reverse("admin:chat_querylog_changelist"),
            "/manage/accuracy/": reverse("evaluation:dashboard"),
        }
        for short, target in cases.items():
            self.assertRedirects(self.client.get(short), target, fetch_redirect_response=False)

    def test_redirect_keeps_filters(self):
        response = self.client.get("/manage/usage/?outcome=error")
        self.assertEqual(response["Location"], reverse("chat:usage") + "?outcome=error")

    def test_signed_out_users_go_to_the_site_login(self):
        self.client.logout()
        response = self.client.get("/manage/")
        self.assertRedirects(response, f"{reverse('home:login')}?next=/manage/", fetch_redirect_response=False)

    def test_patients_are_refused_and_see_no_staff_menu(self):
        self.client.force_login(User.objects.create_user("patient", password="pw"))
        self.assertEqual(self.client.get("/manage/").status_code, 403)
        self.assertNotContains(self.client.get(reverse("home:settings")), 'aria-label="Staff tools"')

    def test_staff_menu_on_site_pages(self):
        page = self.client.get(reverse("chat:page"))
        self.assertContains(page, 'aria-label="Staff tools"')
        self.assertContains(page, f'href="{reverse("evaluation:dashboard")}"')

    def test_staff_only_see_tools_they_have_permission_for(self):
        staff = User.objects.create_user("staff", password="pw", is_staff=True)
        self.client.force_login(staff)
        response = self.client.get("/manage/")
        self.assertNotContains(response, f'href="{reverse("chat:usage")}"')
        staff.user_permissions.add(Permission.objects.get(codename="view_usagelog"))
        staff = User.objects.get(pk=staff.pk)  # clear the permission cache
        self.client.force_login(staff)
        self.assertContains(self.client.get("/manage/"), f'href="{reverse("chat:usage")}"')
        