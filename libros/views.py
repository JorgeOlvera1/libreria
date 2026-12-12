from decimal import Decimal, InvalidOperation

from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,
    UserPassesTestMixin,
)
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from .forms import FormularioLibro, FormularioResena
from .models import Libro, Resena


def datos_de_resenas(libro):
    return {
        "resenas": libro.resenas.select_related("autor"),
        "estadisticas": libro.resenas.aggregate(
            promedio=Avg("calificacion"), total=Count("id")
        ),
    }


class VistaNuevoLibro(PermissionRequiredMixin, CreateView):
    model = Libro
    form_class = FormularioLibro
    template_name = "libros/nuevo_libro.html"
    permission_required = "libros.add_libro"


class VistaEditarLibro(PermissionRequiredMixin, UpdateView):
    model = Libro
    form_class = FormularioLibro
    context_object_name = "libro"
    template_name = "libros/editar_libro.html"
    permission_required = "libros.change_libro"


class VistaEliminarLibro(PermissionRequiredMixin, DeleteView):
    model = Libro
    context_object_name = "libro"
    template_name = "libros/eliminar_libro.html"
    permission_required = "libros.delete_libro"
    success_url = reverse_lazy("lista_libros")


class VistaListaLibros(ListView):
    model = Libro
    queryset = Libro.objects.annotate(
        promedio=Avg("resenas__calificacion")
    ).order_by("titulo", "pk")
    context_object_name = "libros"
    template_name = "libros/lista_libros.html"


class VistaBusqueda(ListView):
    model = Libro
    context_object_name = "libros"
    template_name = "libros/busqueda.html"
    paginate_by = 10

    def get_queryset(self):
        self.consulta = self.request.GET.get("q", "").strip()
        self.precio_max = self.request.GET.get("precio_max", "").strip()
        libros = Libro.objects.annotate(
            promedio=Avg("resenas__calificacion")
        ).order_by("titulo", "pk")

        if not self.consulta:
            return libros.none()

        libros = libros.filter(
            Q(titulo__unaccent__icontains=self.consulta)
            | Q(autor__unaccent__icontains=self.consulta)
        )

        if self.precio_max:
            try:
                precio_maximo = Decimal(self.precio_max)
            except (InvalidOperation, ValueError):
                pass
            else:
                if precio_maximo.is_finite() and precio_maximo >= 0:
                    libros = libros.filter(precio__lte=precio_maximo)

        return libros

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        parametros = self.request.GET.copy()
        parametros.pop("page", None)
        context["consulta"] = self.consulta
        context["precio_max"] = self.precio_max
        context["querystring"] = parametros.urlencode()
        return context


class VistaDetalleLibro(DetailView):
    model = Libro
    context_object_name = "libro"
    template_name = "libros/detalle_libro.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["ya_reseno"] = (
            self.request.user.is_authenticated
            and self.object.resenas.filter(autor=self.request.user).exists()
        )
        context["ya_compro"] = (
            self.request.user.is_authenticated
            and self.object.ordenes.filter(
                comprador=self.request.user,
                estado="pagada",
            ).exists()
        )
        context["form"] = FormularioResena()
        context.update(datos_de_resenas(self.object))
        return context


class VistaNuevaResena(LoginRequiredMixin, CreateView):
    model = Resena
    form_class = FormularioResena
    template_name = "libros/detalle_libro.html"
    http_method_names = ["post"]

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        self.libro = get_object_or_404(Libro, pk=kwargs["pk"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["libro"] = self.libro
        context.update(datos_de_resenas(self.libro))
        return context

    def form_valid(self, form):
        if self.libro.resenas.filter(autor=self.request.user).exists():
            form.add_error(None, "Ya escribiste una reseña de este libro.")
            return self.form_invalid(form)
        form.instance.libro = self.libro
        form.instance.autor = self.request.user
        return super().form_valid(form)


class VistaEditarResena(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Resena
    form_class = FormularioResena
    context_object_name = "resena"
    template_name = "libros/editar_resena.html"

    def test_func(self):
        return self.get_object().autor == self.request.user


class VistaEliminarResena(
    LoginRequiredMixin, UserPassesTestMixin, SuccessMessageMixin, DeleteView
):
    model = Resena
    context_object_name = "resena"
    template_name = "libros/eliminar_resena.html"
    success_message = "Se eliminó la reseña."

    def test_func(self):
        usuario = self.request.user
        return self.get_object().autor == usuario or usuario.has_perm(
            "libros.moderar_resenas"
        )

    def get_success_url(self):
        return self.object.libro.get_absolute_url()
