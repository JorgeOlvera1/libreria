from django.contrib import admin
from django.templatetags.static import static
from django.utils.html import format_html

from .models import Libro, Resena


class ResenaInline(admin.TabularInline):
    model = Resena
    extra = 0


@admin.register(Libro)
class LibroAdmin(admin.ModelAdmin):
    list_display = ["titulo", "autor", "precio", "portada_preview"]
    inlines = [ResenaInline]

    @admin.display(description="Portada")
    def portada_preview(self, obj):
        if obj.portada:
            return format_html(
                '<img src="{}" width="30" alt="{}">', obj.portada.url, obj.titulo
            )
        return format_html(
            '<img src="{}" width="30" alt="Sin portada">',
            static("img/sin-portada.svg"),
        )
