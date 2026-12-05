"""Tests for the demo data command behind the Usage logs demo (#12)."""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from chat.models import QueryLog
from chat.services.rag import STYLE_LABELS
from chat.services.usage import day_start, usage_summary


def seed(*args):
    call_command("seed_usage_demo", *args, stdout=StringIO())


class SeedUsageDemoTests(TestCase):
    def test_fills_previous_days_and_leaves_today_empty(self):
        seed("--days", "13")
        today_start = day_start(timezone.localdate())
        self.assertGreater(QueryLog.objects.count(), 30)
        self.assertFalse(QueryLog.objects.filter(created_at__gte=today_start).exists())
        summary = usage_summary()
        self.assertEqual(summary["totals"]["today"], 0)
        self.assertEqual(sum(1 for d in summary["chart"] if d["count"]), 13)

    def test_rows_have_every_outcome_intent_and_realistic_fields(self):
        seed()
        logs = QueryLog.objects.all()
        self.assertEqual(set(logs.values_list("status", flat=True)), {"ok", "off_topic", "error"})
        self.assertTrue(set(logs.values_list("intent", flat=True)) <= set(STYLE_LABELS))
        self.assertEqual(len(set(logs.values_list("intent", flat=True))), 3)
        for log in logs:
            self.assertTrue(log.question)
            self.assertGreater(log.latency_ms, 0)
            self.assertEqual(bool(log.sources), log.status == "ok")

    def test_rerunning_replaces_instead_of_duplicating(self):
        seed()
        first = QueryLog.objects.count()
        seed()
        self.assertEqual(QueryLog.objects.count(), first)

    def test_clear_removes_only_demo_rows(self):
        real = QueryLog.objects.create(
            status="ok", latency_ms=1500,
            question="What should I do if I miss a dose of my medicine?",  # also a demo question
        )
        seed()
        seed("--clear")
        self.assertEqual(list(QueryLog.objects.values_list("pk", flat=True)), [real.pk])