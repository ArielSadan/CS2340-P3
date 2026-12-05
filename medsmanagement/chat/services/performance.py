
from datetime import timedelta
from statistics import median

from django.conf import settings
from django.db.models import Avg, Count, Max, Q
from django.utils import timezone

from chat.models import QueryLog

WINDOWS = {"24": ("Last 24 hours", 24), "168": ("Last 7 days", 168), "720": ("Last 30 days", 720)}
DEFAULT_WINDOW = "24"


def settings_targets():
    """(slow threshold in ms, % of answers that must be under it, highest acceptable failure %)."""
    return (
        getattr(settings, "CHATBOT_PERFORMANCE_THRESHOLD_MS", 5000),
        getattr(settings, "CHATBOT_PERFORMANCE_TARGET_PCT", 90),
        getattr(settings, "CHATBOT_PERFORMANCE_MAX_FAILURE_PCT", 5),
    )


def performance_summary(window=DEFAULT_WINDOW, now=None):
    window = window if window in WINDOWS else DEFAULT_WINDOW
    label, hours = WINDOWS[window]
    now = now or timezone.now()
    threshold_ms, target_pct, max_failure_pct = settings_targets()

    logs = QueryLog.objects.filter(created_at__gte=now - timedelta(hours=hours))
    m = logs.aggregate(
        total=Count("id"),
        answered=Count("id", filter=Q(status="ok")),
        off_topic=Count("id", filter=Q(status="off_topic")),
        failures=Count("id", filter=Q(status="error")),
        slow=Count("id", filter=Q(latency_ms__gt=threshold_ms)),
        avg_ms=Avg("latency_ms"),
        max_ms=Max("latency_ms"),
    )
    total = m["total"]
    latencies = list(logs.values_list("latency_ms", flat=True))
    m["median_ms"] = median(latencies) if latencies else None
    m["failure_pct"] = 100 * m["failures"] / total if total else None
    m["within_target"] = total - m["slow"]
    m["within_target_pct"] = 100 * m["within_target"] / total if total else None

    if not total:
        status = "no_data"
    elif m["within_target_pct"] >= target_pct and m["failure_pct"] <= max_failure_pct:
        status = "ok"
    else:
        status = "attention"

    return {
        "window": window,
        "window_label": label,
        "windows": [(key, name) for key, (name, _) in WINDOWS.items()],
        "metrics": m,
        "status": status,
        "threshold_ms": threshold_ms,
        "threshold_s": threshold_ms / 1000,
        "target_pct": target_pct,
        "max_failure_pct": max_failure_pct,
        "slowest": list(logs.order_by("-latency_ms", "-created_at")[:10]),
        "recent_failures": list(logs.filter(status="error").order_by("-created_at")[:10]),
    }