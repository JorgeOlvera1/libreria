import re

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialApp
from django.conf import settings
from django.contrib.auth import SESSION_KEY, get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import resolve, reverse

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
        cache.clear()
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
        self.assertRedirects(respuesta, reverse("account_email_verification_sent"))
        self.assertFalse(respuesta.wsgi_request.user.is_authenticated)
        usuario = Usuario.objects.get(email="lectora@ejemplo.mx")
        self.assertEqual(usuario.username, "lectora")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            mail.outbox[0].subject, "[Librería] Confirma tu correo electrónico"
        )
        self.assertEqual(mail.outbox[0].from_email, settings.DEFAULT_FROM_EMAIL)


class PruebasIngreso(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = Usuario.objects.create_user(
            username="ana",
            email="ana@ejemplo.mx",
            password="Clave-segura-2026",
        )
        EmailAddress.objects.create(
            user=self.usuario,
            email=self.usuario.email,
            verified=True,
            primary=True,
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

    def test_ingreso_sin_confirmar_no_entra(self):
        EmailAddress.objects.update(verified=False)
        respuesta = self.client.post(
            reverse("account_login"),
            {"login": "ana@ejemplo.mx", "password": "Clave-segura-2026"},
        )
        self.assertRedirects(respuesta, reverse("account_email_verification_sent"))
        self.assertFalse(respuesta.wsgi_request.user.is_authenticated)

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
        self.assertContains(resp_get, "Cancelar")

        resp_post = self.client.post(reverse("account_logout"))
        self.assertRedirects(resp_post, reverse("inicio"))
        self.assertFalse(resp_post.wsgi_request.user.is_authenticated)
        self.assertNotIn(SESSION_KEY, self.client.session)

        respuesta_inicio = self.client.get(reverse("inicio"))
        self.assertFalse(respuesta_inicio.wsgi_request.user.is_authenticated)


class PruebasCorreo(TestCase):
    def setUp(self):
        cache.clear()

    def enlace_del_correo(self):
        return re.search(r"http://testserver(\S+)", mail.outbox[-1].body).group(1)

    def assert_correo_con_alternativa_html(self, mensaje):
        self.assertTrue(mensaje.body.strip())
        self.assertTrue(
            any(
                alternativa.mimetype == "text/html"
                for alternativa in mensaje.alternatives
            )
        )

    def test_confirmar_correo(self):
        self.client.post(
            reverse("account_signup"),
            {
                "email": "lectora@ejemplo.mx",
                "password1": "Clave-segura-2026",
                "password2": "Clave-segura-2026",
            },
        )
        self.assert_correo_con_alternativa_html(mail.outbox[-1])
        enlace = self.enlace_del_correo()
        respuesta = self.client.get(enlace)
        self.assertContains(respuesta, "¿Confirmas que")
        respuesta = self.client.post(enlace)
        self.assertRedirects(respuesta, reverse("inicio"))
        self.assertTrue(respuesta.wsgi_request.user.is_authenticated)
        self.assertTrue(EmailAddress.objects.get(email="lectora@ejemplo.mx").verified)

    def test_enlace_invalido(self):
        respuesta = self.client.get(reverse("account_confirm_email", args=["xyz"]))
        self.assertContains(respuesta, "no es válido")

    def test_reiniciar_contrasena(self):
        usuario = Usuario.objects.create_user(
            username="ana", email="ana@ejemplo.mx", password="Clave-vieja-2026"
        )
        EmailAddress.objects.create(
            user=usuario, email=usuario.email, verified=True, primary=True
        )
        respuesta = self.client.post(
            reverse("account_reset_password"), {"email": "ana@ejemplo.mx"}
        )
        self.assertRedirects(respuesta, reverse("account_reset_password_done"))
        self.assert_correo_con_alternativa_html(mail.outbox[-1])
        self.assertEqual(mail.outbox[0].subject, "[Librería] Restablece tu contraseña")
        respuesta = self.client.get(self.enlace_del_correo(), follow=True)
        formulario = respuesta.redirect_chain[-1][0]
        respuesta = self.client.post(
            formulario,
            {"password1": "Clave-nueva-2026", "password2": "Clave-nueva-2026"},
        )
        self.assertRedirects(respuesta, reverse("account_reset_password_from_key_done"))
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password("Clave-nueva-2026"))

    def test_pagina_reinicio_enviado(self):
        respuesta = self.client.get(reverse("account_reset_password_done"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "account/password_reset_done.html")
        self.assertContains(respuesta, "Revisa tu correo")

    def test_reinicio_para_correo_desconocido(self):
        respuesta = self.client.post(
            reverse("account_reset_password"), {"email": "desconocida@ejemplo.mx"}
        )
        self.assertRedirects(respuesta, reverse("account_reset_password_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "[Librería] Cuenta desconocida")
        respuesta = self.client.get(reverse("account_reset_password_done"))
        self.assertContains(respuesta, "Si existe una cuenta con esa dirección")
        self.assertNotContains(respuesta, "desconocida@ejemplo.mx")


@override_settings(SOCIALACCOUNT_PROVIDERS={})
class PruebasRedesSociales(TestCase):
    proveedores = ["discord", "github", "gitlab", "google"]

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
        for nombre in ["Discord", "GitHub", "GitLab", "Google"]:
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

    @override_settings(
        SOCIALACCOUNT_PROVIDERS={
            "google": {
                "APPS": [
                    {
                        "client_id": "id-de-prueba",
                        "secret": "secreto-de-prueba",
                    }
                ],
                "AUTH_PARAMS": {"prompt": "select_account"},
            }
        }
    )
    def test_google_redirige_con_selector_de_cuenta(self):
        respuesta = self.client.post(reverse("google_login"))
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(
            respuesta["Location"].startswith("https://accounts.google.com/")
        )
        self.assertIn("prompt=select_account", respuesta["Location"])
