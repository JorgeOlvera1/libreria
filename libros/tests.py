import io
import os
import shutil
import tempfile
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.cache import cache
from django.core.management import call_command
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
    def setUp(self):
        cache.clear()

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
    def setUp(self):
        cache.clear()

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
        self.assertTemplateUsed(respuesta, "403.html")
        self.assertContains(respuesta, "Acceso denegado", status_code=403)
        self.resena.refresh_from_db()
        self.assertEqual(self.resena.comentario, "Una obra maestra.")


class PruebasBusqueda(TestCase):
    def setUp(self):
        cache.clear()

    @classmethod
    def setUpTestData(cls):
        cls.arbol = Libro.objects.create(
            titulo="El árbol de la ciencia", autor="Pío Baroja", precio="180.00"
        )
        cls.autor_accentuado = Libro.objects.create(
            titulo="Libro del autor", autor="José Hernández", precio="100.00"
        )
        cls.paramo = Libro.objects.create(
            titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00"
        )
        cls.economico = Libro.objects.create(
            titulo="Libro económico", autor="Autora", precio="100.00"
        )
        cls.caro = Libro.objects.create(
            titulo="Libro caro", autor="Autora", precio="200.00"
        )
        cls.url = reverse("busqueda")
        for numero in range(22):
            Libro.objects.create(
                titulo="Paginación %02d" % numero,
                autor="Autora",
                precio="150.00",
            )

    def test_busca_titulo_sin_acentos_y_sin_mayusculas(self):
        respuesta = self.client.get(self.url, {"q": "ARBOL"})

        self.assertContains(respuesta, self.arbol.titulo)
        self.assertNotContains(respuesta, self.paramo.titulo)

    def test_busca_autor_sin_acentos(self):
        respuesta = self.client.get(self.url, {"q": "HERNANDEZ"})

        self.assertContains(respuesta, self.autor_accentuado.titulo)
        self.assertNotContains(respuesta, self.arbol.titulo)

    def test_busqueda_no_distingue_mayusculas(self):
        respuesta = self.client.get(self.url, {"q": "PEDRO"})

        self.assertContains(respuesta, self.paramo.titulo)

    def test_precio_maximo_es_opcional_y_filtra_resultados(self):
        respuesta_sin_limite = self.client.get(self.url, {"q": "Libro"})
        respuesta_con_limite = self.client.get(
            self.url, {"q": "Libro", "precio_max": "150"}
        )

        self.assertContains(respuesta_sin_limite, self.economico.titulo)
        self.assertContains(respuesta_sin_limite, self.caro.titulo)
        self.assertContains(respuesta_con_limite, self.economico.titulo)
        self.assertNotContains(respuesta_con_limite, self.caro.titulo)

    def test_precio_maximo_invalido_o_negativo_no_produce_error(self):
        for precio_max in ("no-es-numero", "-1"):
            with self.subTest(precio_max=precio_max):
                respuesta = self.client.get(
                    self.url, {"q": "Libro", "precio_max": precio_max}
                )
                self.assertEqual(respuesta.status_code, 200)

    def test_pagina_dos_conserva_parametros_y_no_duplica_page(self):
        respuesta = self.client.get(
            self.url,
            {"q": "Paginación", "precio_max": "200", "page": "2"},
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["page_obj"].number, 2)
        self.assertEqual(
            respuesta.context["querystring"], "q=Paginaci%C3%B3n&precio_max=200"
        )
        self.assertContains(respuesta, 'value="Paginación"')
        self.assertContains(respuesta, 'value="200"')
        self.assertContains(
            respuesta,
            "?q=Paginaci%C3%B3n&amp;precio_max=200&amp;page=2",
        )
        self.assertContains(
            respuesta,
            "?q=Paginaci%C3%B3n&amp;precio_max=200&amp;page=1",
        )
        self.assertContains(
            respuesta,
            "?q=Paginaci%C3%B3n&amp;precio_max=200&amp;page=3",
        )
        self.assertEqual(len(respuesta.context["object_list"]), 10)


class PruebasRendimiento(TestCase):
    def setUp(self):
        cache.clear()

    @classmethod
    def setUpTestData(cls):
        cls.lectores = [
            Usuario.objects.create_user(
                username=f"lector{numero}",
                email=f"lector{numero}@ejemplo.mx",
                password="Clave-segura-2026",
            )
            for numero in range(5)
        ]
        cls.libros = [
            Libro.objects.create(
                titulo=f"Rendimiento {numero:02d}",
                autor="Autora de prueba",
                precio="100.00",
            )
            for numero in range(12)
        ]
        for libro in cls.libros:
            for lector in cls.lectores:
                Resena.objects.create(
                    libro=libro,
                    autor=lector,
                    calificacion=4,
                    comentario="Muy bueno.",
                )

    def test_lista_usa_una_consulta_con_promedio_anotado(self):
        with self.assertNumQueries(1):
            respuesta = self.client.get(reverse("lista_libros"))

        self.assertContains(respuesta, "★ 4.0")

    def test_detalle_mantiene_tres_consultas_con_varias_resenas(self):
        with self.assertNumQueries(3):
            respuesta = self.client.get(self.libros[0].get_absolute_url())

        self.assertContains(respuesta, "lector4")
        self.assertContains(respuesta, "(5 reseñas)")

    def test_busqueda_mantiene_consultas_fijas_y_muestra_promedio(self):
        with self.assertNumQueries(2):
            respuesta = self.client.get(reverse("busqueda"), {"q": "Rendimiento"})

        self.assertContains(respuesta, "★ 4.0")
        self.assertEqual(len(respuesta.context["object_list"]), 10)


class PruebasCacheListaLibros(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lectora = Usuario.objects.create_user(
            username="lectora-cache",
            email="lectora-cache@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.otro_lector = Usuario.objects.create_user(
            username="lector-cache",
            email="lector-cache@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.libro = Libro.objects.create(
            titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00"
        )
        Resena.objects.create(
            libro=cls.libro,
            autor=cls.lectora,
            calificacion=5,
            comentario="Una obra maestra.",
        )

    def setUp(self):
        cache.clear()

    def obtener_lista(self):
        return self.client.get(reverse("lista_libros"))

    def test_la_segunda_peticion_usa_el_fragmento_en_cache(self):
        primera_respuesta = self.obtener_lista()
        self.assertContains(primera_respuesta, "Pedro Páramo")

        with self.assertNumQueries(0):
            segunda_respuesta = self.obtener_lista()

        self.assertContains(segunda_respuesta, "★ 5.0")

    def test_guardar_o_borrar_libro_invalida_el_fragmento(self):
        self.obtener_lista()
        libro_nuevo = Libro.objects.create(
            titulo="Aura", autor="Carlos Fuentes", precio="159.00"
        )
        respuesta = self.obtener_lista()
        self.assertContains(respuesta, "Aura")

        libro_nuevo.titulo = "Aura, edición revisada"
        libro_nuevo.save()
        respuesta = self.obtener_lista()
        self.assertContains(respuesta, "Aura, edición revisada")
        self.assertNotContains(respuesta, "Aura</strong>")

        libro_nuevo.delete()
        self.assertNotContains(self.obtener_lista(), "Aura, edición revisada")

    def test_guardar_o_borrar_resena_invalida_el_promedio_en_cache(self):
        self.obtener_lista()
        resena = Resena.objects.create(
            libro=self.libro,
            autor=self.otro_lector,
            calificacion=1,
            comentario="No me gustó.",
        )
        self.assertContains(self.obtener_lista(), "★ 3.0")

        resena.calificacion = 3
        resena.save()
        self.assertContains(self.obtener_lista(), "★ 4.0")

        resena.delete()
        self.assertContains(self.obtener_lista(), "★ 5.0")


class PruebasPermisosLibrosYResenas(TestCase):
    def setUp(self):
        cache.clear()

    @classmethod
    def setUpTestData(cls):
        cls.catalogo = Usuario.objects.create_user(
            username="catalogo",
            email="catalogo@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.gestor = Usuario.objects.create_user(
            username="gestor",
            email="gestor@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.autora = Usuario.objects.create_user(
            username="autora",
            email="autora@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.moderadora = Usuario.objects.create_user(
            username="moderadora",
            email="moderadora@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.otro_lector = Usuario.objects.create_user(
            username="lector",
            email="lector@ejemplo.mx",
            password="Clave-segura-2026",
        )

        permisos = {
            permiso.codename: permiso
            for permiso in Permission.objects.filter(
                content_type__app_label="libros",
                codename__in=[
                    "add_libro",
                    "change_libro",
                    "delete_libro",
                    "moderar_resenas",
                ],
            )
        }
        cls.catalogo.user_permissions.add(permisos["add_libro"])
        cls.gestor.user_permissions.add(
            permisos["change_libro"], permisos["delete_libro"]
        )
        cls.moderadora.user_permissions.add(permisos["moderar_resenas"])

        cls.libro = Libro.objects.create(
            titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00"
        )
        cls.resena = Resena.objects.create(
            libro=cls.libro,
            autor=cls.autora,
            calificacion=5,
            comentario="Una obra maestra.",
        )

    def test_vistas_de_libro_requieren_permiso_y_anonimos_van_al_login(self):
        urls = [
            reverse("nuevo_libro"),
            reverse("editar_libro", args=[self.libro.pk]),
            reverse("eliminar_libro", args=[self.libro.pk]),
        ]
        self.client.force_login(self.otro_lector)
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

        self.client.logout()
        for url in urls:
            with self.subTest(url=url):
                respuesta = self.client.get(url)
                login_url = (
                    f"{reverse('account_login')}?{urlencode({'next': url})}"
                )
                self.assertRedirects(respuesta, login_url)

    def test_usuario_con_permisos_crea_edita_y_elimina_libros(self):
        url_nuevo = reverse("nuevo_libro")
        self.client.force_login(self.catalogo)
        self.assertTemplateUsed(self.client.get(url_nuevo), "libros/nuevo_libro.html")
        respuesta = self.client.post(
            url_nuevo,
            {
                "titulo": "Aura",
                "autor": "Carlos Fuentes",
                "precio": "159.00",
            },
        )
        libro_nuevo = Libro.objects.get(titulo="Aura")
        self.assertRedirects(respuesta, libro_nuevo.get_absolute_url())

        self.client.force_login(self.gestor)
        url_editar = reverse("editar_libro", args=[self.libro.pk])
        self.assertTemplateUsed(
            self.client.get(url_editar), "libros/editar_libro.html"
        )
        respuesta = self.client.post(
            url_editar,
            {
                "titulo": "Pedro Páramo, edición revisada",
                "autor": "Juan Rulfo",
                "precio": "199.00",
            },
        )
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.libro.refresh_from_db()
        self.assertEqual(self.libro.titulo, "Pedro Páramo, edición revisada")

        url_eliminar = reverse("eliminar_libro", args=[self.libro.pk])
        self.assertTemplateUsed(
            self.client.get(url_eliminar), "libros/eliminar_libro.html"
        )
        respuesta = self.client.post(url_eliminar)
        self.assertRedirects(respuesta, reverse("lista_libros"))
        self.assertFalse(Libro.objects.filter(pk=self.libro.pk).exists())
        self.assertFalse(Resena.objects.filter(pk=self.resena.pk).exists())

    def test_botones_de_libros_solo_aparecen_con_el_permiso_correspondiente(self):
        url_lista = reverse("lista_libros")
        url_agregar = reverse("nuevo_libro")
        url_editar = reverse("editar_libro", args=[self.libro.pk])
        url_eliminar = reverse("eliminar_libro", args=[self.libro.pk])

        self.client.force_login(self.catalogo)
        self.assertContains(self.client.get(url_lista), url_agregar)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertNotContains(respuesta, url_editar)
        self.assertNotContains(respuesta, url_eliminar)

        self.client.force_login(self.gestor)
        self.assertNotContains(self.client.get(url_lista), url_agregar)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, url_editar)
        self.assertContains(respuesta, url_eliminar)

        self.client.force_login(self.otro_lector)
        self.assertNotContains(self.client.get(url_lista), url_agregar)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertNotContains(respuesta, url_editar)
        self.assertNotContains(respuesta, url_eliminar)

    def test_permisos_y_botones_de_resena_para_autora_moderadora_y_otro_lector(self):
        url_editar = reverse("editar_resena", args=[self.resena.pk])
        url_eliminar = reverse("eliminar_resena", args=[self.resena.pk])
        url_detalle = self.libro.get_absolute_url()

        self.assertFalse(self.autora.has_perm("libros.moderar_resenas"))
        self.assertTrue(self.moderadora.has_perm("libros.moderar_resenas"))
        self.assertFalse(self.otro_lector.has_perm("libros.moderar_resenas"))

        self.client.force_login(self.autora)
        respuesta = self.client.get(url_detalle)
        self.assertContains(respuesta, url_editar)
        self.assertContains(respuesta, url_eliminar)

        self.client.force_login(self.moderadora)
        respuesta = self.client.get(url_detalle)
        self.assertNotContains(respuesta, url_editar)
        self.assertContains(respuesta, url_eliminar)

        self.client.force_login(self.otro_lector)
        respuesta = self.client.get(url_detalle)
        self.assertNotContains(respuesta, url_editar)
        self.assertNotContains(respuesta, url_eliminar)

    def test_autora_puede_editar_y_eliminar_su_resena(self):
        self.client.force_login(self.autora)
        url_editar = reverse("editar_resena", args=[self.resena.pk])
        respuesta = self.client.post(
            url_editar,
            {"calificacion": "4", "comentario": "La releería."},
        )
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.resena.refresh_from_db()
        self.assertEqual(self.resena.comentario, "La releería.")

        respuesta = self.client.post(
            reverse("eliminar_resena", args=[self.resena.pk])
        )
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.assertFalse(Resena.objects.filter(pk=self.resena.pk).exists())

    def test_moderadora_puede_eliminar_pero_no_editar_resenas_ajenas(self):
        self.client.force_login(self.moderadora)
        respuesta = self.client.get(reverse("editar_resena", args=[self.resena.pk]))
        self.assertEqual(respuesta.status_code, 403)

        respuesta = self.client.post(
            reverse("eliminar_resena", args=[self.resena.pk])
        )
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.assertFalse(Resena.objects.filter(pk=self.resena.pk).exists())

    def test_otro_lector_no_puede_editar_ni_eliminar_resenas_ajenas(self):
        self.client.force_login(self.otro_lector)
        self.assertEqual(
            self.client.get(reverse("editar_resena", args=[self.resena.pk])).status_code,
            403,
        )
        respuesta = self.client.post(
            reverse("eliminar_resena", args=[self.resena.pk])
        )
        self.assertEqual(respuesta.status_code, 403)
        self.assertTrue(Resena.objects.filter(pk=self.resena.pk).exists())

    def test_comando_crear_grupos_es_idempotente_y_asigna_permisos_correctos(self):
        primera_salida = StringIO()
        segunda_salida = StringIO()
        call_command("crear_grupos", stdout=primera_salida)
        call_command("crear_grupos", stdout=segunda_salida)

        self.assertIn("Grupo 'Catálogo' creado.", primera_salida.getvalue())
        self.assertIn("Grupo 'Moderación' creado.", primera_salida.getvalue())
        self.assertIn("Grupo 'Catálogo' ya existía.", segunda_salida.getvalue())
        self.assertIn("Grupo 'Moderación' ya existía.", segunda_salida.getvalue())

        catalogo = Group.objects.get(name="Catálogo")
        moderacion = Group.objects.get(name="Moderación")
        self.assertSetEqual(
            set(catalogo.permissions.values_list("codename", flat=True)),
            {"add_libro", "change_libro", "view_libro"},
        )
        self.assertSetEqual(
            set(moderacion.permissions.values_list("codename", flat=True)),
            {"moderar_resenas"},
        )


MEDIA_DE_PRUEBA = tempfile.mkdtemp()


def imagen_de_prueba(nombre="portada.jpg"):
    archivo = io.BytesIO()
    Image.new("RGB", (40, 60), "brown").save(archivo, "JPEG")
    return SimpleUploadedFile(nombre, archivo.getvalue(), content_type="image/jpeg")


@override_settings(MEDIA_ROOT=MEDIA_DE_PRUEBA)
class PruebasPortadas(TestCase):
    def setUp(self):
        cache.clear()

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

    def test_rechaza_imagen_valida_con_extension_html(self):
        formulario = self.formulario_libro(imagen_de_prueba("portada.html"))

        self.assertFalse(formulario.is_valid())
        self.assertIn("portada", formulario.errors)
        self.assertFalse(Libro.objects.exists())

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
