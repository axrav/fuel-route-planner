from django.urls import path
from django.views.generic import TemplateView

from .views import RouteView

urlpatterns = [
    path("", TemplateView.as_view(template_name="planner/index.html"), name="home"),
    path("api/route/", RouteView.as_view(), name="route"),
]
