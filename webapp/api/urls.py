"""URL configuration for the public API (v1)."""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

app_name = 'api'

router = DefaultRouter()
router.register(r'companies', views.CompanyViewSet, basename='company')

urlpatterns = [
    path('', include(router.urls)),
    path('companies/<str:symbol>/charts/', views.company_charts, name='company_charts'),
    path('companies/<str:symbol>/financials/', views.company_financials, name='company_financials'),
    path('screener/', views.screener_api, name='screener'),
    path('sectors/', views.sector_list, name='sector_list'),
    path('sectors/<str:name>/', views.sector_detail_api, name='sector_detail'),
    path('health-scores/', views.health_scores, name='health_scores'),
    path('compare/', views.compare_api, name='compare'),
]
