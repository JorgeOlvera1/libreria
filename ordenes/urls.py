from django.urls import path

from .views import VistaComprarLibro, VistaOrdenCancelada, VistaOrdenExito

urlpatterns = [
    path("comprar/<uuid:pk>/", VistaComprarLibro.as_view(), name="comprar_libro"),
    path("exito/", VistaOrdenExito.as_view(), name="orden_exito"),
    path("cancelado/", VistaOrdenCancelada.as_view(), name="orden_cancelado"),
]
