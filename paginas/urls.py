from django.urls import path
from .views import VistaPaginaInicio, VistaPaginaAcercaDe

urlpatterns = [
    path("", VistaPaginaInicio.as_view(), name="inicio"),
    path("acerca-de/", VistaPaginaAcercaDe.as_view(), name="acerca_de"),
]
