"""URL configuration for the public website."""
from django.urls import path
from . import views

app_name = 'companies'

urlpatterns = [
    path('', views.home, name='home'),
    path('companies/', views.company_list, name='company_list'),
    path('company/<str:symbol>/', views.company_detail, name='company_detail'),
    path('compare/', views.compare, name='compare'),
    path('screener/', views.screener, name='screener'),
    path('sector/<str:name>/', views.sector_detail, name='sector_detail'),
]
