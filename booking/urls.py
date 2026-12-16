from django.urls import path

from . import views
from .api import MyReservationsAPI

app_name = 'booking'

urlpatterns = [
    path("api/reservations/", MyReservationsAPI.as_view(), name="reservation_api"),
    path('', views.reservation_list, name='list'),
    path('equipment/', views.catalog, name='catalog'),
    path('new/', views.reservation_form, name='create'),
    path('<int:pk>/edit/', views.reservation_form, name='edit'),
    path('<int:pk>/cancel/', views.reservation_cancel, name='cancel'),
    path('<int:pk>/delete/', views.reservation_delete, name='delete'),
]
