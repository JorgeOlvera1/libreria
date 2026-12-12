from datetime import timedelta
from decimal import Decimal
import hashlib
import hmac
import json
import time
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from libros.models import Libro

from .models import Orden

SECRETO_WEBHOOK_PRUEBA = "whsec_prueba"


def firmar_payload(payload, secreto=SECRETO_WEBHOOK_PRUEBA):
    timestamp = int(time.time())
    firma = hmac.new(
        secreto.encode(),
        f"{timestamp}.{payload}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"t={timestamp},v1={firma}"


@override_settings(STRIPE_WEBHOOK_SECRET=SECRETO_WEBHOOK_PRUEBA)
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

    def test_usuario_no_puede_iniciar_otra_compra_de_un_libro_pagado(self):
        Orden.objects.create(
            comprador=self.lectora,
            libro=self.libro,
            precio=self.libro.precio,
            estado=Orden.Estado.PAGADA,
        )
        self.client.force_login(self.lectora)

        respuesta = self.client.post(reverse("comprar_libro", args=[self.libro.pk]))

        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.assertEqual(Orden.objects.count(), 1)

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

    def test_detalle_oculta_compra_si_el_usuario_ya_pago_el_libro(self):
        Orden.objects.create(
            comprador=self.lectora,
            libro=self.libro,
            precio=self.libro.precio,
            estado=Orden.Estado.PAGADA,
        )
        self.client.force_login(self.lectora)

        respuesta = self.client.get(self.libro.get_absolute_url())

        self.assertContains(respuesta, "Ya lo compraste")
        self.assertContains(respuesta, reverse("mis_ordenes"))
        self.assertNotContains(respuesta, reverse("comprar_libro", args=[self.libro.pk]))

    def crear_orden(self, *, comprador=None, libro=None, estado=Orden.Estado.PENDIENTE):
        return Orden.objects.create(
            comprador=comprador or self.lectora,
            libro=libro or self.libro,
            precio=self.libro.precio,
            estado=estado,
            sesion_stripe="cs_test_123",
        )

    def payload_evento(self, *, payment_status="paid"):
        return json.dumps(
            {
                "id": "evt_test_webhook",
                "object": "event",
                "api_version": "2024-06-20",
                "created": int(time.time()),
                "data": {
                    "object": {
                        "id": "cs_test_123",
                        "object": "checkout.session",
                        "payment_status": payment_status,
                    }
                },
                "livemode": False,
                "pending_webhooks": 1,
                "request": {"id": None, "idempotency_key": None},
                "type": "checkout.session.completed",
            }
        )

    def enviar_webhook(
        self, payload, secreto=SECRETO_WEBHOOK_PRUEBA, cliente=None
    ):
        return (cliente or self.client).post(
            reverse("webhook_stripe"),
            payload,
            content_type="application/json",
            headers={"Stripe-Signature": firmar_payload(payload, secreto)},
        )

    def test_webhook_firmado_paga_la_orden_y_envia_un_correo_una_sola_vez(self):
        orden = self.crear_orden()
        payload = self.payload_evento()

        primera_respuesta = self.enviar_webhook(payload)
        orden.refresh_from_db()
        primera_fecha_pago = orden.fecha_pago
        segunda_respuesta = self.enviar_webhook(payload)
        orden.refresh_from_db()

        self.assertEqual(primera_respuesta.status_code, 200)
        self.assertEqual(segunda_respuesta.status_code, 200)
        self.assertEqual(orden.estado, Orden.Estado.PAGADA)
        self.assertIsNotNone(primera_fecha_pago)
        self.assertEqual(orden.fecha_pago, primera_fecha_pago)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.lectora.email])
        self.assertIn(self.libro.titulo, mail.outbox[0].body)

    def test_webhook_no_requiere_sesion_ni_token_csrf(self):
        orden = self.crear_orden()
        cliente = Client(enforce_csrf_checks=True)

        respuesta = self.enviar_webhook(
            self.payload_evento(), cliente=cliente
        )

        self.assertEqual(respuesta.status_code, 200)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PAGADA)

    def test_webhook_rechaza_firma_o_payload_invalidos(self):
        orden = self.crear_orden()
        payload = self.payload_evento()

        respuesta_firma = self.enviar_webhook(payload, "whsec_incorrecto")
        respuesta_payload = self.enviar_webhook("payload inválido")

        self.assertEqual(respuesta_firma.status_code, 400)
        self.assertEqual(respuesta_payload.status_code, 400)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)
        self.assertEqual(mail.outbox, [])

    def test_webhook_de_pago_no_completado_deja_orden_pendiente(self):
        orden = self.crear_orden()

        respuesta = self.enviar_webhook(self.payload_evento(payment_status="unpaid"))

        self.assertEqual(respuesta.status_code, 200)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)
        self.assertIsNone(orden.fecha_pago)
        self.assertEqual(mail.outbox, [])

    def test_mis_compras_solo_muestra_ordenes_pagadas_del_usuario_en_orden_reciente(self):
        libro_antiguo = Libro.objects.create(
            titulo="Libro antiguo", autor="Autora", precio="20.00"
        )
        libro_reciente = Libro.objects.create(
            titulo="Libro reciente", autor="Autor", precio="30.00"
        )
        antiguo = self.crear_orden(
            libro=libro_antiguo, estado=Orden.Estado.PAGADA
        )
        reciente = self.crear_orden(
            libro=libro_reciente, estado=Orden.Estado.PAGADA
        )
        pendiente = self.crear_orden(estado=Orden.Estado.PENDIENTE)
        otro_comprador = get_user_model().objects.create_user(
            username="otro",
            email="otro@ejemplo.mx",
            password="Clave-segura-2026",
        )
        orden_ajena = self.crear_orden(
            comprador=otro_comprador, estado=Orden.Estado.PAGADA
        )
        reciente.creada = timezone.now()
        reciente.save(update_fields=["creada"])
        antiguo.creada = timezone.now() - timedelta(days=1)
        antiguo.save(update_fields=["creada"])
        pendiente.creada = timezone.now() + timedelta(days=1)
        pendiente.save(update_fields=["creada"])

        self.client.force_login(self.lectora)
        respuesta = self.client.get(reverse("mis_ordenes"))

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            list(respuesta.context["ordenes"]),
            [reciente, antiguo],
        )
        self.assertNotIn(orden_ajena, respuesta.context["ordenes"])
        self.assertNotContains(respuesta, pendiente.libro.titulo)

    def test_mis_compras_requiere_sesion(self):
        respuesta = self.client.get(reverse("mis_ordenes"))

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse("account_login"), respuesta.url)
