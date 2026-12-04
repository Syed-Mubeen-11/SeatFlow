from django.urls import path

from . import views

app_name = 'bookings'

urlpatterns = [
    path('', views.my_bookings, name='my_bookings'),
    path('holds/', views.active_holds, name='active_holds'),
    path('holds/create/<slug:slug>/', views.create_hold_view, name='create_hold'),
    path('holds/<str:reference>/confirm/', views.confirm_hold_view, name='confirm_hold'),
    path('holds/<str:reference>/cancel/', views.cancel_hold_view, name='cancel_hold'),
    path('overview/', views.organiser_booking_overview, name='organiser_overview'),
    path('<str:reference>/cancel/', views.cancel_booking_view, name='cancel_booking'),
    path('<str:reference>/', views.booking_detail, name='detail'),
]
