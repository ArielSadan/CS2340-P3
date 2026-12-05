"""Staff tools overview: /manage/

One front door for administrators and developers. It only LINKS to the existing
pages (knowledge base, usage logs, performance, accuracy tests) and shows a few
read-only numbers; it does not replace or change any of them. The /manage/<tool>/
addresses in staff_urls.py redirect to where each page already lives.
"""
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .models import Document, DocumentChunk
from .services.usage import usage_summary
from .usage_views import can_view_usage_logs


def _latest_evaluation():
    """Most recent accuracy run, or None. Read-only; tolerant if the app is missing."""
    try:
        from evaluation.models import EvaluationRun
        return EvaluationRun.objects.order_by("-created_at").first()
    except Exception:  # evaluation app not installed or not migrated yet
        return None


def tools_for(user):
    """The staff tools this user may open, in the order they are used in a demo."""
    usage = usage_summary() if can_view_usage_logs(user) else None
    run = _latest_evaluation()
    tools = [
        {
            "key": "knowledge",
            "title": "Developer tools",
            "stories": "Stories #5, #6, #7, #8, #11",
            "description": "The knowledge base page: add files, web pages or text, review them before ingesting, edit prompt "
                           "styles, and clear or reload the knowledge base.",
            "url": reverse("knowledge:developer"),
            "stats": [
                ("Documents", Document.objects.count()),
                ("Searchable chunks", DocumentChunk.objects.count()),
            ],
            "note": "",
            "allowed": user.is_staff,
        },
        {
            "key": "usage",
            "title": "Usage logs",
            "stories": "Story #12",
            "description": "Number of questions, timestamps, response times, intents, sources and "
                           "outcomes, with search, filters and a queries-per-day chart.",
            "url": reverse("chat:usage"),
            "stats": [
                ("Queries today", usage["totals"]["today"]),
                ("Last 7 days", usage["totals"]["week"]),
            ] if usage else [],
            "note": "",
            "allowed": usage is not None,
        },
        {
            "key": "performance",
            "title": "Performance",
            "stories": "Story #10",
            "description": "Failures, failure rate, average and slowest response times for the "
                           "last 24 hours, 7 days or 30 days.",
            "url": reverse("admin:chat_querylog_changelist"),
            "stats": [
                ("Avg response, 7 days",
                 f"{usage['totals']['week_avg_ms']:.0f} ms" if usage and usage["totals"]["week_avg_ms"] is not None else "–"),
            ] if usage else [],
            "note": "Opens in the Django admin. Use “View site” at the top to come back.",
            "allowed": user.is_staff and user.has_perm("chat.view_querylog"),
        },
        {
            "key": "accuracy",
            "title": "Accuracy tests",
            "stories": "Story #9",
            "description": "Results of the known-question test set: accuracy, sources found and "
                           "each question's pass or fail.",
            "url": reverse("evaluation:dashboard"),
            "stats": [
                ("Last run", f"{run.accuracy:.0f}% of {run.total}" if run else "Not run yet"),
            ],
            "note": "New runs: python manage.py run_evaluation",
            "allowed": user.is_staff,
        },
    ]
    return [tool for tool in tools if tool["allowed"]]


@require_GET
@never_cache
def staff_home(request):
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
    if not (request.user.is_active and request.user.is_staff):
        raise PermissionDenied("Only administrators and developers can open staff tools.")
    return render(request, "chat/staff.html", {
        "tools": tools_for(request.user),
        "show_admin": request.user.is_staff,
    })