import uuid

from django.contrib.auth.models import User
from django.core import serializers
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.html import strip_tags

from main.forms import NewsForm
from main.models import News


class NewsModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="secret")

    def test_string_representation_and_defaults(self):
        news = News.objects.create(title="Sample", content="Body text", user=self.user)
        self.assertEqual(str(news), "Sample")
        self.assertEqual(news.category, "update")
        self.assertEqual(news.news_views, 0)
        self.assertFalse(news.is_featured)
        self.assertFalse(news.is_news_hot)

    def test_is_news_hot_threshold_and_increment(self):
        news = News.objects.create(title="Popular", content="Hit", news_views=20)
        self.assertFalse(news.is_news_hot)
        news.increment_views()
        self.assertTrue(news.is_news_hot)
        refreshed_news = News.objects.get(pk=news.pk)
        self.assertEqual(refreshed_news.news_views, 21)

    def test_like_toggle_and_state_helpers(self):
        news = News.objects.create(title="Likable", content="Great", user=self.user)
        self.assertEqual(news.like_count(), 0)
        self.assertFalse(news.is_liked_by(self.user))

        liked = news.toggle_like(self.user)
        self.assertTrue(liked)
        self.assertTrue(news.is_liked_by(self.user))
        self.assertEqual(news.like_count(), 1)

        liked_again = news.toggle_like(self.user)
        self.assertFalse(liked_again)
        self.assertFalse(news.is_liked_by(self.user))
        self.assertEqual(news.like_count(), 0)


class NewsFormTests(TestCase):
    def test_form_strips_html_tags(self):
        form = NewsForm(
            data={
                "title": "<b>Headline</b>",
                "content": "<script>alert('x')</script>Body",
                "category": "match",
                "thumbnail": "https://example.com/thumb.jpg",
                "is_featured": True,
            }
        )
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["title"], strip_tags("<b>Headline</b>"))
        self.assertEqual(form.cleaned_data["content"], strip_tags("<script>alert('x')</script>Body"))


class ViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="user", password="password123")
        self.other_user = User.objects.create_user(username="other", password="password123")
        self.news_owned = News.objects.create(
            title="Owned",
            content="Content",
            user=self.user,
            category="match",
            news_views=5,
        )
        self.other_news = News.objects.create(
            title="Other",
            content="Else",
            user=self.other_user,
            category="transfer",
        )

    def test_show_main_requires_login(self):
        response = self.client.get(reverse("main:show_main"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("main:login").rstrip("/")))

    def test_show_main_lists_news_based_on_filter(self):
        self.client.login(username="user", password="password123")
        response_all = self.client.get(reverse("main:show_main"))
        self.assertEqual({news.title for news in response_all.context["news_list"]}, {"Owned", "Other"})

        response_mine = self.client.get(reverse("main:show_main"), {"filter": "mine"})
        self.assertEqual({news.title for news in response_mine.context["news_list"]}, {"Owned"})

    def test_create_news_creates_entry(self):
        self.client.login(username="user", password="password123")
        payload = {
            "title": "New item",
            "content": "Some content",
            "category": "analysis",
            "thumbnail": "",
            "is_featured": True,
        }
        response = self.client.post(reverse("main:create_news"), payload)
        self.assertEqual(response.status_code, 302)
        created_news = News.objects.get(title="New item")
        self.assertEqual(created_news.user, self.user)
        self.assertTrue(created_news.is_featured)

    def test_show_news_increments_views(self):
        self.client.login(username="user", password="password123")
        initial_views = self.news_owned.news_views
        response = self.client.get(reverse("main:show_news", args=[self.news_owned.id]))
        self.assertEqual(response.status_code, 200)
        self.news_owned.refresh_from_db()
        self.assertEqual(self.news_owned.news_views, initial_views + 1)
        self.assertEqual(response.context["news"].title, "Owned")

    def test_show_json_and_show_json_by_id(self):
        self.client.login(username="user", password="password123")
        response_list = self.client.get(reverse("main:show_json"))
        self.assertEqual(response_list.status_code, 200)
        data = response_list.json()
        self.assertEqual(len(data), 2)
        lookup = {item["id"]: item for item in data}
        owned_payload = lookup[str(self.news_owned.id)]
        other_payload = lookup[str(self.other_news.id)]
        self.assertEqual(owned_payload["like_count"], 0)
        self.assertFalse(owned_payload["is_liked"])
        self.assertEqual(other_payload["like_count"], 0)
        self.assertFalse(other_payload["is_liked"])

        response_detail = self.client.get(reverse("main:show_json_by_id", args=[self.news_owned.id]))
        self.assertEqual(response_detail.status_code, 200)
        detail = response_detail.json()
        self.assertEqual(detail["id"], str(self.news_owned.id))
        self.assertEqual(detail["user_username"], self.user.username)
        self.assertEqual(detail["like_count"], 0)
        self.assertFalse(detail["is_liked"])

        toggle_response = self.client.post(reverse("main:toggle_like", args=[self.news_owned.id]))
        self.assertEqual(toggle_response.status_code, 200)
        toggle_payload = toggle_response.json()
        self.assertTrue(toggle_payload["liked"])
        self.assertEqual(toggle_payload["like_count"], 1)

        response_detail_after = self.client.get(reverse("main:show_json_by_id", args=[self.news_owned.id]))
        self.assertEqual(response_detail_after.status_code, 200)
        detail_after = response_detail_after.json()
        self.assertTrue(detail_after["is_liked"])
        self.assertEqual(detail_after["like_count"], 1)

        missing_response = self.client.get(reverse("main:show_json_by_id", args=[uuid.uuid4()]))
        self.assertEqual(missing_response.status_code, 404)
        self.assertEqual(missing_response.json(), {"detail": "Not found"})

    def test_show_xml_and_show_xml_by_id(self):
        response_xml = self.client.get(reverse("main:show_xml"))
        self.assertEqual(response_xml.status_code, 200)
        self.assertEqual(response_xml["Content-Type"], "application/xml")
        serialized = serializers.serialize("xml", News.objects.all())
        self.assertEqual(response_xml.content.decode(), serialized)

        response_xml_id = self.client.get(reverse("main:show_xml_by_id", args=[self.news_owned.id]))
        self.assertEqual(response_xml_id.status_code, 200)
        self.assertIn("Owned", response_xml_id.content.decode())

    def test_register_login_and_logout_flow(self):
        register_data = {
            "username": "newuser",
            "password1": "complexpass123",
            "password2": "complexpass123",
        }
        response_register = self.client.post(reverse("main:register"), register_data)
        self.assertEqual(response_register.status_code, 302)
        self.assertTrue(User.objects.filter(username="newuser").exists())

        login_response = self.client.post(
            reverse("main:login"),
            {"username": "newuser", "password": "complexpass123"},
        )
        self.assertEqual(login_response.status_code, 302)
        self.assertIn("last_login", self.client.cookies)

        logout_response = self.client.get(reverse("main:logout"))
        self.assertEqual(logout_response.status_code, 302)
        self.assertIn("last_login", logout_response.cookies)
        self.assertEqual(logout_response.cookies["last_login"].value, "")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_edit_and_delete_news(self):
        self.client.login(username="user", password="password123")
        response_get = self.client.get(reverse("main:edit_news", args=[self.news_owned.id]))
        self.assertEqual(response_get.status_code, 200)

        response_post = self.client.post(
            reverse("main:edit_news", args=[self.news_owned.id]),
            {
                "title": "Updated",
                "content": "Updated content",
                "category": "rumor",
                "thumbnail": "",
                "is_featured": False,
            },
        )
        self.assertEqual(response_post.status_code, 302)
        self.news_owned.refresh_from_db()
        self.assertEqual(self.news_owned.title, "Updated")
        self.assertEqual(self.news_owned.category, "rumor")

        delete_response = self.client.get(reverse("main:delete_news", args=[self.news_owned.id]))
        self.assertEqual(delete_response.status_code, 302)
        self.assertFalse(News.objects.filter(pk=self.news_owned.id).exists())

    def test_add_news_entry_ajax_strips_html(self):
        self.client.login(username="user", password="password123")
        payload = {
            "title": "<b>Ajax title</b>",
            "content": "<i>Ajax content</i>",
            "category": "analysis",
            "thumbnail": "https://example.com/thumb.png",
            "is_featured": "on",
        }
        response = self.client.post(reverse("main:add_news_entry_ajax"), payload)
        self.assertEqual(response.status_code, 201)
        ajax_news = News.objects.get(title="Ajax title")
        self.assertEqual(ajax_news.content, "Ajax content")
        self.assertTrue(ajax_news.is_featured)
        self.assertEqual(ajax_news.user, self.user)

    def test_toggle_like_requires_authentication(self):
        response = self.client.post(reverse("main:toggle_like", args=[self.news_owned.id]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith('/login'))

    def test_toggle_like_adds_and_removes_like(self):
        self.client.login(username="user", password="password123")
        like_url = reverse("main:toggle_like", args=[self.news_owned.id])

        first_response = self.client.post(like_url)
        self.assertEqual(first_response.status_code, 200)
        first_payload = first_response.json()
        self.assertTrue(first_payload["liked"])
        self.assertEqual(first_payload["like_count"], 1)
        self.news_owned.refresh_from_db()
        self.assertTrue(self.news_owned.likes.filter(pk=self.user.pk).exists())

        second_response = self.client.post(like_url)
        self.assertEqual(second_response.status_code, 200)
        second_payload = second_response.json()
        self.assertFalse(second_payload["liked"])
        self.assertEqual(second_payload["like_count"], 0)
        self.news_owned.refresh_from_db()
        self.assertFalse(self.news_owned.likes.filter(pk=self.user.pk).exists())
