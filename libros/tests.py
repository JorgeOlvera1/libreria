import io
import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.forms import modelform_factory
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.http import urlencode
from PIL import Image

from .models import Libro, Resena


Usuario = get_user_model()


class PruebasModelosLibros(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lectora = Usuario.objects.create_user(
            username="lectora",
            email="lectora@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.libro = Libro.objects.create(
            titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00"
        )
        cls.resena = Resena.objects.create(
            libro=cls.libro,
            autor=cls.lectora,
            calificacion=5,
            comentario="Una obra maestra.",
        )

    def test_libro_y_promedio(self):
        self.assertEqual(str(self.libro), "Pedro Páramo")
        self.assertEqual(str(self.libro.precio), "189.00")
        self.assertEqual(self.libro.calificacion_promedio(), 5)
        self.assertEqual(
            self.libro.get_absolute_url(),
            reverse("detalle_libro", args=[self.libro.pk]),
        )

    def test_libros_se_ordenan_por_titulo(self):
        Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        self.assertEqual(
            list(Libro.objects.values_list("titulo", flat=True)),
            ["Aura", "Pedro Páramo"],
        )

    def test_resena_y_calificacion(self):
        self.assertEqual(str(self.resena), "Una obra maestra.")
        self.assertEqual(self.resena.get_calificacion_display(), "★★★★★")
        self.assertEqual(self.resena.get_absolute_url(), self.libro.get_absolute_url())
        self.assertIsNone(
            Libro.objects.create(
                titulo="Libro sin reseñas", autor="Autora", precio="10.00"
            ).calificacion_promedio()
        )

    def test_restriccion_de_una_resena_por_usuario_y_libro(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Resena.objects.create(
                    libro=self.libro,
                    autor=self.lectora,
                    calificacion=4,
                    comentario="Una segunda reseña.",
                )


class PruebasVistasLibros(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lectora = Usuario.objects.create_user(
            username="lectora",
            email="lectora@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.otro_lector = Usuario.objects.create_user(
            username="lector",
            email="lector@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.libro = Libro.objects.create(
            titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00"
        )
        cls.resena = Resena.objects.create(
            libro=cls.libro,
            autor=cls.lectora,
            calificacion=5,
            comentario="Una obra maestra.",
        )

    def test_lista_libros(self):
        respuesta = self.client.get(reverse("lista_libros"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Pedro Páramo")
        self.assertTemplateUsed(respuesta, "libros/lista_libros.html")

    def test_detalle_muestra_resena_y_solo_su_autora_ve_editar(self):
        url_edicion = reverse("editar_resena", args=[self.resena.pk])

        self.client.force_login(self.lectora)
        respuesta_autora = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta_autora, "Una obra maestra.")
        self.assertContains(respuesta_autora, url_edicion)

        self.client.force_login(self.otro_lector)
        respuesta_lector = self.client.get(self.libro.get_absolute_url())
        self.assertNotContains(respuesta_lector, url_edicion)

    def test_detalle_libro_inexistente(self):
        respuesta = self.client.get(
            "/libros/12345678-1234-1234-1234-123456789012/"
        )
        self.assertEqual(respuesta.status_code, 404)

    def test_visitante_sin_sesion_va_al_login_para_resenar(self):
        url = reverse("nueva_resena", args=[self.libro.pk])
        respuesta = self.client.post(
            url, {"calificacion": "4", "comentario": "Breve y extraña."}
        )
        url_login = f"{reverse('account_login')}?{urlencode({'next': url})}"
        self.assertRedirects(respuesta, url_login)
        self.assertEqual(Resena.objects.count(), 1)

    def test_publicar_resena(self):
        self.client.force_login(self.otro_lector)
        respuesta = self.client.post(
            reverse("nueva_resena", args=[self.libro.pk]),
            {"calificacion": "4", "comentario": "Breve y extraña."},
        )
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        resena = Resena.objects.get(autor=self.otro_lector)
        self.assertEqual(resena.libro, self.libro)
        self.assertEqual(resena.calificacion, 4)

    def test_no_se_puede_publicar_una_segunda_resena(self):
        self.client.force_login(self.lectora)
        respuesta = self.client.post(
            reverse("nueva_resena", args=[self.libro.pk]),
            {"calificacion": "4", "comentario": "Otra opinión."},
        )
        self.assertContains(respuesta, "Ya escribiste una reseña de este libro.")
        self.assertEqual(Resena.objects.count(), 1)

    def test_editar_resena_propietaria(self):
        self.client.force_login(self.lectora)
        url = reverse("editar_resena", args=[self.resena.pk])
        respuesta = self.client.post(
            url,
            {"calificacion": "3", "comentario": "La releería."},
        )
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.resena.refresh_from_db()
        self.assertEqual(self.resena.calificacion, 3)
        self.assertEqual(self.resena.comentario, "La releería.")

    def test_otro_usuario_no_puede_editar_resena(self):
        self.client.force_login(self.otro_lector)
        respuesta = self.client.get(reverse("editar_resena", args=[self.resena.pk]))
        self.assertEqual(respuesta.status_code, 403)
        self.resena.refresh_from_db()
        self.assertEqual(self.resena.comentario, "Una obra maestra.")


MEDIA_DE_PRUEBA = tempfile.mkdtemp()


def imagen_de_prueba(nombre="portada.jpg"):
    archivo = io.BytesIO()
    Image.new("RGB", (40, 60), "brown").save(archivo, "JPEG")
    return SimpleUploadedFile(nombre, archivo.getvalue(), content_type="image/jpeg")


@override_settings(MEDIA_ROOT=MEDIA_DE_PRUEBA)
class PruebasPortadas(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_DE_PRUEBA, ignore_errors=True)

    def formulario_libro(self, portada):
        formulario = modelform_factory(
            Libro, fields=["titulo", "autor", "precio", "portada"]
        )
        return formulario(
            data={
                "titulo": "Balún Canán",
                "autor": "Rosario Castellanos",
                "precio": "199.00",
            },
            files={"portada": portada},
        )

    def test_acepta_y_guarda_una_portada_valida(self):
        formulario = self.formulario_libro(imagen_de_prueba())

        self.assertTrue(formulario.is_valid(), formulario.errors)
        libro = formulario.save()
        self.assertTrue(libro.portada.name.startswith("portadas/"))
        self.assertTrue(os.path.isfile(libro.portada.path))

    def test_rechaza_una_portada_mayor_a_dos_megabytes(self):
        archivo = io.BytesIO()
        ruido = Image.frombytes("RGB", (1000, 1000), os.urandom(1000 * 1000 * 3))
        ruido.save(archivo, "PNG")
        formulario = self.formulario_libro(
            SimpleUploadedFile(
                "grande.png", archivo.getvalue(), content_type="image/png"
            )
        )

        self.assertFalse(formulario.is_valid())
        self.assertIn(
            "La portada no puede pesar más de 2 MB.", formulario.errors["portada"]
        )
        self.assertFalse(Libro.objects.exists())

    def test_lista_y_detalle_muestran_la_imagen_generica(self):
        libro = Libro.objects.create(
            titulo="Libro sin portada", autor="Autora", precio="10.00"
        )
        imagen_generica = "/static/img/sin-portada.svg"

        self.assertContains(self.client.get(reverse("lista_libros")), imagen_generica)
        self.assertContains(self.client.get(libro.get_absolute_url()), imagen_generica)

    def test_admin_muestra_miniatura_de_portada_y_respaldo_generico(self):
        con_portada = Libro.objects.create(
            titulo="Con portada", autor="Autor", precio="20.00"
        )
        con_portada.portada.save("portada.jpg", imagen_de_prueba(), save=True)
        Libro.objects.create(titulo="Sin portada", autor="Autora", precio="10.00")
        administrador = Usuario.objects.create_superuser(
            username="admin",
            email="admin@ejemplo.mx",
            password="Clave-segura-2026",
        )
        self.client.force_login(administrador)

        respuesta = self.client.get(reverse("admin:libros_libro_changelist"))

        self.assertContains(respuesta, con_portada.portada.url)
        self.assertContains(respuesta, "/static/img/sin-portada.svg")
