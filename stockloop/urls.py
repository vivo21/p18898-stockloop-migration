from django.urls import path, re_path

from core import views

urlpatterns = [
    path("api/v1/warehouses", views.warehouses),
    path("api/v1/products", views.products),
    path("api/v1/stock/<str:sku>", views.stock),
    path("api/v1/reservations", views.reservations),
    path("api/v1/reservations/<str:rid>", views.reservation_detail),
    path("api/v1/reservations/<str:rid>/release", views.release),
    path("api/v1/reservations/<str:rid>/pick", views.pick),
    path("api/v1/ledger", views.ledger),
    re_path(r"^.*$", views.not_found),
]
