
import json
import random
from datetime import datetime, time, timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from chat.models import Document, QueryLog
from chat.services.rag import detect_intent

GOLDEN_FILE = Path(settings.BASE_DIR) / "evaluation" / "golden_questions.json"

# Rephrasings so every response style (quick / explain / details) shows up in the log.
EXTRA_ON_TOPIC = [
    "What should I do if I miss a dose of my medicine?",
    "Briefly, how should I store my pills?",
    "Can you explain why grapefruit juice matters with some medicines?",
    "Explain what polypharmacy means in plain English.",
    "Tell me more about pill organizers and reminder tools.",
    "Walk me through how to make a list of all my medicines.",
    "Why should I bring all my medicine bottles to my doctor visit?",
    "In a few words, is it safe to drink alcohol with my medicines?",
    "Give me more details about the teach-back method.",
    "How do I ask my pharmacist for a large-print label?",
]
EXTRA_OFF_TOPIC = [
    "What's a good recipe for banana bread?",
    "Who won the football game last night?",
    "How do I reset my email password?",
]
# Shown as the source when nothing has been ingested yet.
PLACEHOLDER_SOURCES = [
    {"title": "Safe use of medicines for older adults", "url": ""},
    {"title": "Medicines and you: a guide for older adults", "url": ""},
    {"title": "Health literacy and medication use in older adults", "url": ""},
]


def demo_questions():
    """(on-topic questions, off-topic questions)."""
    on_topic, off_topic = list(EXTRA_ON_TOPIC), list(EXTRA_OFF_TOPIC)
    try:
        cases = json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cases = []
    for case in cases:
        question = (case.get("question") or "").strip()
        if not question:
            continue
        (off_topic if case.get("expected_status") == "off_topic" else on_topic).append(question)
    return on_topic, off_topic


def demo_rows(queryset=None):
    """Existing demo rows: a demo question saved on a whole second."""
    on_topic, off_topic = demo_questions()
    questions = set(on_topic) | set(off_topic)
    queryset = QueryLog.objects.all() if queryset is None else queryset
    return [
        pk for pk, question, created in queryset.filter(question__in=questions)
        .values_list("pk", "question", "created_at")
        if created.microsecond == 0
    ]


class Command(BaseCommand):
    help = "Add realistic demo history for the Usage logs and Performance pages (or remove it)."

    def add_arguments(self, parser):
        parser.add_argument("--clear", action="store_true", help="Only remove earlier demo rows.")
        parser.add_argument("--days", type=int, default=13,
                            help="How many days before today to fill (default 13, max 60).")
        parser.add_argument("--seed", type=int, default=2340, help="Random seed, for repeatable data.")

    def handle(self, *args, **options):
        removed = self.clear()
        if options["clear"]:
            self.stdout.write(self.style.SUCCESS(f"Removed {removed} demo rows."))
            return

        days = max(1, min(options["days"], 60))
        rng = random.Random(options["seed"])
        on_topic, off_topic = demo_questions()
        sources = self.available_sources()
        today = timezone.localdate()
        created = 0

        with transaction.atomic():
            for offset in range(days, 0, -1):
                day = today - timedelta(days=offset)
                # Gentle upward trend, quieter at weekends.
                count = rng.randint(3, 6) + (days - offset) // 3
                if day.weekday() >= 5:
                    count = max(1, count // 2)
                for _ in range(count):
                    self.add_row(rng, day, on_topic, off_topic, sources)
                    created += 1

        self.stdout.write(self.style.SUCCESS(
            f"Added {created} demo queries over the {days} days before today"
            + (f" (replaced {removed} earlier demo rows)." if removed else ".")
        ))
        if sources is PLACEHOLDER_SOURCES:
            self.stdout.write(self.style.WARNING(
                "No documents are ingested yet, so placeholder source titles were used. "
                "Ingest your documents first and run this again to use their real titles and links."
            ))
        self.stdout.write("Today is left empty: ask a few questions on /chat/ to show live logging.")

    def clear(self):
        ids = demo_rows()
        QueryLog.objects.filter(pk__in=ids).delete()
        return len(ids)

    def available_sources(self):
        docs = [
            {"title": doc.title, "url": doc.source_url}
            for doc in Document.objects.filter(chunks__isnull=False).distinct().order_by("id")[:10]
        ]
        return docs or PLACEHOLDER_SOURCES

    def add_row(self, rng, day, on_topic, off_topic, sources):
        roll = rng.random()
        if roll < 0.20:
            question = rng.choice(off_topic)
            status, latency, used = "off_topic", rng.randint(280, 950), []
        else:
            question = rng.choice(on_topic)
            if roll < 0.27:  # about 7% failures: mostly LLM timeouts, a few retrieval errors
                status, used = "error", []
                latency = rng.randint(25000, 26500) if rng.random() < 0.7 else rng.randint(150, 600)
            else:
                status = "ok"
                latency = int(min(6500, max(900, rng.gauss(2300, 750))))
                used = rng.sample(sources, k=min(len(sources), rng.choice([1, 1, 2])))

        log = QueryLog.objects.create(
            status=status, latency_ms=latency, question=question,
            intent=detect_intent(question), sources=used,
        )
        moment = time(rng.randint(8, 20), rng.randint(0, 59), rng.randint(0, 59))
        when = timezone.make_aware(datetime.combine(day, moment))  # microsecond 0 marks demo rows
        QueryLog.objects.filter(pk=log.pk).update(created_at=when)  # created_at is auto_now_add