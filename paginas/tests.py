from django.conf import settings
from django.test import SimpleTestCase
from django.urls import resolve, reverse

from .views import VistaPaginaInicio, VistaPaginaAcercaDe


class PruebasPaginaInicio(SimpleTestCase):
    def setUp(self):
        url = reverse("inicio")
        self.respuesta = self.client.get(url)

    def test_url_existe_en_ubicacion_correcta(self):
        respuesta = self.client.get("/")
        self.assertEqual(respuesta.status_code, 200)

    def test_url_disponible_por_nombre(self):
        self.assertEqual(self.respuesta.status_code, 200)

    def test_nombre_plantilla_correcto(self):
        self.assertTemplateUsed(self.respuesta, "inicio.html")
        self.assertTemplateUsed(self.respuesta, "_base.html")

    def test_html_contiene_texto_esperado(self):
        self.assertContains(self.respuesta, "Página de inicio")
        self.assertContains(
            self.respuesta,
            '<h1 class="display-5 fw-bold">Página de inicio</h1>',
            html=True,
            count=1,
        )

    def test_html_no_contiene_texto_incorrecto(self):
        self.assertNotContains(self.respuesta, "Texto que no debe aparecer")

    def test_url_resuelve_vista_inicio(self):
        vista = resolve("/")
        self.assertEqual(vista.func.view_class, VistaPaginaInicio)
        self.assertEqual(vista.url_name, "inicio")

    def test_pie_de_pagina_y_estaticos(self):
        self.assertContains(self.respuesta, 'id="anio-actual"')
        self.assertContains(self.respuesta, "Librería")
        self.assertContains(self.respuesta, "js/base.js")
        self.assertContains(self.respuesta, "img/logo.svg")
        self.assertContains(self.respuesta, "bootstrap.min.css")


class PruebasPaginaAcercaDe(SimpleTestCase):
    def setUp(self):
        url = reverse("acerca_de")
        self.respuesta = self.client.get(url)

    def test_url_existe_en_ubicacion_correcta(self):
        respuesta = self.client.get("/acerca-de/")
        self.assertEqual(respuesta.status_code, 200)

    def test_url_disponible_por_nombre(self):
        self.assertEqual(self.respuesta.status_code, 200)

    def test_nombre_plantilla_correcto(self):
        self.assertTemplateUsed(self.respuesta, "acerca_de.html")
        self.assertTemplateUsed(self.respuesta, "_base.html")

    def test_html_contiene_texto_esperado(self):
        self.assertContains(self.respuesta, "Acerca de")
        self.assertContains(self.respuesta, "<h1>Acerca de</h1>", html=True, count=1)
        self.assertContains(self.respuesta, "paginas/css/acerca_de.css")

    def test_html_no_contiene_texto_incorrecto(self):
        self.assertNotContains(self.respuesta, "Texto que no debe aparecer")

    def test_url_resuelve_vista_acerca_de(self):
        vista = resolve("/acerca-de/")
        self.assertEqual(vista.func.view_class, VistaPaginaAcercaDe)
        self.assertEqual(vista.url_name, "acerca_de")


class PruebasErroresYAdmin(SimpleTestCase):
    def test_pagina_404_propia(self):
        respuesta = self.client.get("/ruta-inexistente/")

        self.assertEqual(respuesta.status_code, 404)
        self.assertTemplateUsed(respuesta, "404.html")
        self.assertContains(respuesta, "No encontramos esa página", status_code=404)

    def test_url_configurada_del_admin_resuelve_y_responde(self):
        url_admin = reverse("admin:index")

        self.assertEqual(url_admin, f"/{settings.ADMIN_URL}")
        self.assertEqual(resolve(url_admin).namespace, "admin")
        self.assertEqual(self.client.get(url_admin).status_code, 302)
