
from rest_framework.routers import DefaultRouter
from django.urls import path, include
from .views import FormDefinitionViewSet, FormResponseViewSet, AnalyticsViewSet

router = DefaultRouter()
router.register(r"definitions", FormDefinitionViewSet, basename="form-definition")
router.register(r"responses", FormResponseViewSet, basename="form-response")

urlpatterns = [
    path("", include(router.urls)),
]

analytics = AnalyticsViewSet.as_view
urlpatterns += [
    path("analytics/overview/", analytics({"get": "overview"}), name="analytics-overview"),
    path("analytics/submissions_timeseries/", analytics({"get": "submissions_timeseries"}), name="analytics-timeseries"),
    path("analytics/status_breakdown/", analytics({"get": "status_breakdown"}), name="analytics-status-breakdown"),
    path("analytics/transitions/", analytics({"get": "transitions"}), name="analytics-transitions"),
    path("analytics/completion_time/", analytics({"get": "completion_time"}), name="analytics-completion-time"),
    path("analytics/hourly_heatmap/", analytics({"get": "hourly_heatmap"}), name="analytics-hourly-heatmap"),
    path("analytics/forms_leaderboard/", analytics({"get": "forms_leaderboard"}), name="analytics-forms-leaderboard"),
]
