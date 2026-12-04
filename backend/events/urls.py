from django.urls import path

from . import views

app_name = 'events'

urlpatterns = [
    path('', views.explore_events, name='explore'),
    path('create/', views.create_event, name='create'),
    path('manage/', views.manage_events, name='manage_list'),
    path('manage/<slug:slug>/', views.manage_event_detail, name='manage_detail'),
    path('<slug:slug>/availability/', views.event_availability_json, name='availability_json'),
    path('<slug:slug>/', views.event_detail, name='detail'),
]
