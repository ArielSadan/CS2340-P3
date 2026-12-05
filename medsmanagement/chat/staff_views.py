
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .models import Document, DocumentChunk
from .services.performance import performance_summary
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
            "description": "Is the chatbot fast and reliable enough? Response-time target, "
                           "failures, failure rate, average and slowest answers for the last "
                           "24 hours, 7 days or 30 days.",
            "url": reverse("staff:performance"),
            "stats": [
                ("Avg response, 7 days",
                 f"{usage['totals']['week_avg_ms']:.0f} ms" if usage and usage["totals"]["week_avg_ms"] is not None else "–"),
            ] if usage else [],
            "note": "",
            "allowed": can_view_performance(user),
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


def can_view_performance(user):
    """Same rule as the admin performance page: staff with permission to view query logs."""
    return user.is_active and user.is_staff and user.has_perm("chat.view_querylog")


@require_GET
@never_cache
def performance_page(request):
    """Story #10 on the website: response-time target, failures and slowest answers."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
    if not can_view_performance(request.user):
        raise PermissionDenied("Only administrators can view chatbot performance.")
    return render(request, "chat/performance_site.html", {
        "perf": performance_summary(request.GET.get("hours")),
        "usage_url": reverse("chat:usage"),
        "admin_url": reverse("admin:chat_querylog_changelist"),
    })