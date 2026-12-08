from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import resolve, reverse
from .forms import FormularioCreacionUsuario
from .views import VistaRegistro

Usuario = get_user_model()


class PruebasUsuarioPersonalizado(TestCase):
    def test_crear_usuario(self):
        usuario = Usuario.objects.create_user(
            username="lector",
            email="lector@ejemplo.com",
            password="clave_segura_123",
            fecha_nacimiento="2000-05-15",
        )
        self.assertEqual(usuario.username, "lector")
        self.assertEqual(usuario.email, "lector@ejemplo.com")
        self.assertEqual(str(usuario.fecha_nacimiento), "2000-05-15")
        self.assertTrue(usuario.is_active)
        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)

    def test_crear_superusuario(self):
        admin_usuario = Usuario.objects.create_superuser(
            username="superlector",
            email="super@ejemplo.com",
            password="clave_segura_123",
        )
        self.assertEqual(admin_usuario.username, "superlector")
        self.assertTrue(admin_usuario.is_active)
        self.assertTrue(admin_usuario.is_staff)
        self.assertTrue(admin_usuario.is_superuser)


class PruebasRegistro(TestCase):
    def setUp(self):
        url = reverse("registro")
        self.respuesta = self.client.get(url)

    def test_plantilla_registro(self):
        self.assertEqual(self.respuesta.status_code, 200)
        self.assertTemplateUsed(self.respuesta, "registration/signup.html")
        self.assertContains(self.respuesta, "Crear cuenta")
        self.assertNotContains(self.respuesta, "Texto inesperado")

    def test_formulario_registro(self):
        formulario = self.respuesta.context.get("form")
        self.assertIsInstance(formulario, FormularioCreacionUsuario)
        self.assertContains(self.respuesta, "csrfmiddlewaretoken")
        self.assertContains(self.respuesta, "form-control")

    def test_url_resuelve_vista_registro(self):
        vista = resolve("/cuentas/registro/")
        self.assertEqual(vista.func.view_class, VistaRegistro)

    def test_registro_crea_usuario_y_redirige(self):
        respuesta = self.client.post(
            reverse("registro"),
            {
                "username": "nuevo_lector",
                "email": "nuevo@ejemplo.com",
                "fecha_nacimiento": "2002-08-20",
                "password1": "ClaveMuySegura2026!",
                "password2": "ClaveMuySegura2026!",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertRedirects(respuesta, reverse("login"))
        self.assertEqual(Usuario.objects.filter(username="nuevo_lector").count(), 1)


class PruebasSesion(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = Usuario.objects.create_user(
            username="ana",
            email="ana@ejemplo.com",
            password="ClaveMuySegura2026!",
        )

    def test_pagina_login_usa_plantilla_correcta(self):
        respuesta = self.client.get(reverse("login"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "registration/login.html")
        self.assertContains(respuesta, "Iniciar sesión")

    def test_inicio_sesion_redirige_a_inicio(self):
        respuesta = self.client.post(
            reverse("login"),
            {"username": "ana", "password": "ClaveMuySegura2026!"},
        )
        self.assertRedirects(respuesta, reverse("inicio"))
        self.assertTrue(respuesta.wsgi_request.user.is_authenticated)

    def test_cierre_sesion_get_405_y_post_redirige_a_inicio(self):
        self.client.force_login(self.usuario)
        resp_get = self.client.get(reverse("logout"))
        self.assertEqual(resp_get.status_code, 405)

        resp_post = self.client.post(reverse("logout"))
        self.assertRedirects(resp_post, reverse("inicio"))
        self.assertFalse(resp_post.wsgi_request.user.is_authenticated)

    def test_inicio_muestra_hola_solo_con_sesion(self):
        resp_anonimo = self.client.get(reverse("inicio"))
        self.assertNotContains(resp_anonimo, "Hola,")
        self.assertContains(resp_anonimo, "Iniciar sesión")
        self.assertContains(resp_anonimo, "Registrarse")

        self.client.force_login(self.usuario)
        resp_autenticado = self.client.get(reverse("inicio"))
        self.assertContains(resp_autenticado, "Hola,")
        self.assertContains(resp_autenticado, "ana")
        self.assertContains(resp_autenticado, "Cerrar sesión")
