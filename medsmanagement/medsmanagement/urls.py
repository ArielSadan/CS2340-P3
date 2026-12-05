from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('', include('home.urls')),
    path('admin/', admin.site.urls),
    path('chat/', include('chat.urls')),
    path('developer/', include('knowledge.urls')),
    path("evaluation/", include("evaluation.urls")),
    # Staff tools overview and short /manage/<tool>/ addresses (redirects only).
    path("manage/", include("chat.staff_urls")),
]