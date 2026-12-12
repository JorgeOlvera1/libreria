from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from libros.models import Libro

from .models import Orden


class PruebasOrdenes(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lectora = get_user_model().objects.create_user(
            username="lectora",
            email="lectora@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.libro = Libro.objects.create(
            titulo="Aura", autor="Carlos Fuentes", precio="159.00"
        )

    def test_comprar_requiere_sesion(self):
        url = reverse("comprar_libro", args=[self.libro.pk])

        respuesta = self.client.post(url)

        self.assertRedirects(respuesta, f"{reverse('account_login')}?next={url}")
        self.assertFalse(Orden.objects.exists())

    @patch("ordenes.views.cliente_stripe")
    def test_checkout_usa_el_precio_de_base_de_datos(self, cliente_stripe):
        crear = cliente_stripe.return_value.v1.checkout.sessions.create
        crear.return_value = SimpleNamespace(
            id="cs_test_123", url="https://checkout.stripe.com/c/pay/cs_test_123"
        )
        self.client.force_login(self.lectora)

        respuesta = self.client.post(
            reverse("comprar_libro", args=[self.libro.pk]), {"precio": "0.01"}
        )

        orden = Orden.objects.get()
        self.assertRedirects(
            respuesta,
            "https://checkout.stripe.com/c/pay/cs_test_123",
            fetch_redirect_response=False,
        )
        self.assertEqual(orden.precio, Decimal("159.00"))
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)
        self.assertEqual(orden.sesion_stripe, "cs_test_123")
        parametros = crear.call_args.kwargs["params"]
        self.assertEqual(
            parametros["line_items"][0]["price_data"]["unit_amount"], 15900
        )
        self.assertEqual(parametros["client_reference_id"], str(orden.id))
        self.assertIn("session_id={CHECKOUT_SESSION_ID}", parametros["success_url"])
        self.assertEqual(
            parametros["cancel_url"],
            f"http://testserver{reverse('orden_cancelado')}",
        )

    def test_get_de_comprar_no_crea_orden(self):
        self.client.force_login(self.lectora)

        respuesta = self.client.get(reverse("comprar_libro", args=[self.libro.pk]))

        self.assertEqual(respuesta.status_code, 405)
        self.assertFalse(Orden.objects.exists())

    def test_vistas_de_retorno_no_marcan_la_orden_como_pagada(self):
        orden = Orden.objects.create(
            comprador=self.lectora,
            libro=self.libro,
            precio=self.libro.precio,
            sesion_stripe="cs_test_123",
        )
        self.client.force_login(self.lectora)

        respuesta_exito = self.client.get(
            reverse("orden_exito"), {"session_id": orden.sesion_stripe}
        )
        respuesta_cancelada = self.client.get(reverse("orden_cancelado"))

        self.assertContains(respuesta_exito, "Estamos confirmando tu pago")
        self.assertContains(respuesta_cancelada, "La orden permanece pendiente")
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)

    def test_detalle_muestra_boton_de_compra_solo_a_usuarios_con_sesion(self):
        url_compra = reverse("comprar_libro", args=[self.libro.pk])

        respuesta_anonima = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta_anonima, "Inicia sesión")
        self.assertNotContains(respuesta_anonima, url_compra)

        self.client.force_login(self.lectora)
        respuesta_autenticada = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta_autenticada, url_compra)
        self.assertContains(respuesta_autenticada, "Comprar")
