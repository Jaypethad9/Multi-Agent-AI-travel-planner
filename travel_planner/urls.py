from django.urls import path
from planner import views

from django.http import HttpResponse

urlpatterns = [
    path('health/', lambda request: HttpResponse('ok')),
    path('', views.dashboard, name='dashboard'),
    path('api/trips/', views.history, name='trip-history'),
    path('api/trips/<str:thread_id>/', views.history, name='saved-trip'),
    path('api/plan/', views.create_plan, name='create_plan'),
    path('api/approve/', views.approve_plan, name='approve_plan'),
]
