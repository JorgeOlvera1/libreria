from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import resolve, reverse
from allauth.socialaccount.models import SocialApp
from django.test import TestCase, override_settings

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
        url = reverse("account_signup")
        self.respuesta = self.client.get(url)

    def test_plantilla_registro(self):
        self.assertEqual(self.respuesta.status_code, 200)
        self.assertTemplateUsed(self.respuesta, "account/signup.html")
        self.assertTemplateUsed(self.respuesta, "_base.html")
        self.assertContains(self.respuesta, "Registrarse")
        self.assertNotContains(self.respuesta, "Hola, ¿estás perdido?")

    def test_formulario_registro(self):
        self.assertContains(self.respuesta, "csrfmiddlewaretoken")
        self.assertContains(self.respuesta, "form-control")
        self.assertContains(self.respuesta, 'name="email"')
        self.assertNotContains(self.respuesta, 'name="username"')

    def test_url_registro(self):
        vista = resolve("/cuentas/signup/")
        self.assertEqual(vista.url_name, "account_signup")

    def test_registro_crea_usuario(self):
        respuesta = self.client.post(
            reverse("account_signup"),
            {
                "email": "lectora@ejemplo.mx",
                "password1": "Clave-segura-2026",
                "password2": "Clave-segura-2026",
            },
        )
        self.assertRedirects(respuesta, reverse("inicio"))
        usuario = Usuario.objects.get(email="lectora@ejemplo.mx")
        self.assertEqual(usuario.username, "lectora")


class PruebasIngreso(TestCase):
    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            username="ana",
            email="ana@ejemplo.mx",
            password="Clave-segura-2026",
        )

    def test_ingreso_con_email(self):
        respuesta = self.client.post(
            reverse("account_login"),
            {"login": "ana@ejemplo.mx", "password": "Clave-segura-2026"},
        )
        self.assertRedirects(respuesta, reverse("inicio"))
        respuesta = self.client.get(reverse("inicio"))
        self.assertContains(respuesta, "ana@ejemplo.mx")
        self.assertContains(respuesta, reverse("account_change_password"))

    def test_ingreso_con_usuario_no_funciona(self):
        respuesta = self.client.post(
            reverse("account_login"),
            {"login": "ana", "password": "Clave-segura-2026"},
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(respuesta.wsgi_request.user.is_authenticated)

    def test_pagina_salida_get_y_cierre_sesion_post(self):
        self.client.force_login(self.usuario)
        resp_get = self.client.get(reverse("account_logout"))
        self.assertEqual(resp_get.status_code, 200)
        self.assertTemplateUsed(resp_get, "account/logout.html")
        self.assertContains(resp_get, "Sí, cerrar sesión")

        resp_post = self.client.post(reverse("account_logout"))
        self.assertRedirects(resp_post, reverse("inicio"))
        self.assertFalse(resp_post.wsgi_request.user.is_authenticated)


@override_settings(SOCIALACCOUNT_PROVIDERS={})
class PruebasRedesSociales(TestCase):
    proveedores = ["discord", "github", "gitlab"]

    def test_sin_aplicaciones_no_hay_botones(self):
        respuesta = self.client.get(reverse("account_login"))
        self.assertNotContains(respuesta, "Continuar con")

    def test_botones_de_proveedores(self):
        for proveedor in self.proveedores:
            SocialApp.objects.create(
                provider=proveedor,
                name=proveedor,
                client_id="id-de-prueba",
                secret="secreto-de-prueba",
            )
        respuesta = self.client.get(reverse("account_login"))
        for nombre in ["Discord", "GitHub", "GitLab"]:
            self.assertContains(respuesta, f"Continuar con {nombre}")

    def test_github_redirige_al_proveedor(self):
        SocialApp.objects.create(
            provider="github",
            name="GitHub",
            client_id="id-de-prueba",
            secret="secreto-de-prueba",
        )
        respuesta = self.client.post(reverse("github_login"))
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(
            respuesta["Location"].startswith("https://github.com/login/oauth/authorize")
        )
        self.assertIn("client_id=id-de-prueba", respuesta["Location"])
        self.assertIn("github%2Flogin%2Fcallback", respuesta["Location"])
