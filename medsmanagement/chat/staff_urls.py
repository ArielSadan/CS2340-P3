from django.urls import path
from django.views.generic import RedirectView

from . import staff_views

app_name = "staff"


def _to(pattern_name):
    return RedirectView.as_view(pattern_name=pattern_name, query_string=True, permanent=False)


urlpatterns = [
    path("", staff_views.staff_home, name="home"),
    path("knowledge/", _to("knowledge:developer"), name="knowledge"),
    path("usage/", _to("chat:usage"), name="usage"),
    path("performance/", _to("admin:chat_querylog_changelist"), name="performance"),
    path("accuracy/", _to("evaluation:dashboard"), name="accuracy"),
]