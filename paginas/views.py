from django.views.generic import TemplateView


class VistaPaginaInicio(TemplateView):
    template_name = "inicio.html"


class VistaPaginaAcercaDe(TemplateView):
    template_name = "acerca_de.html"
