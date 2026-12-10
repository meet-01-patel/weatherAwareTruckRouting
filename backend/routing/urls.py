from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.HealthView.as_view(), name="health"),
    path("geocode/autocomplete/", views.GeocodeAutocompleteView.as_view(), name="geocode-autocomplete"),
    path("routes/analyze/", views.AnalyzeRoutesView.as_view(), name="routes-analyze"),
    path("weather/corridor-heatmap/", views.CorridorHeatmapView.as_view(), name="corridor-heatmap"),
]
