from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Crea los grupos de catálogo y moderación con sus permisos."

    def handle(self, *args, **options):
        configuracion = {
            "Catálogo": [
                ("libro", "add_libro"),
                ("libro", "change_libro"),
                ("libro", "view_libro"),
            ],
            "Moderación": [("resena", "moderar_resenas")],
        }

        for nombre, permisos_requeridos in configuracion.items():
            grupo, creado = Group.objects.get_or_create(name=nombre)
            estado = "creado" if creado else "ya existía"
            permisos = [
                Permission.objects.get(
                    content_type__app_label="libros",
                    content_type__model=modelo,
                    codename=codename,
                )
                for modelo, codename in permisos_requeridos
            ]
            grupo.permissions.set(permisos)
            codenames = ", ".join(permiso.codename for permiso in permisos)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Grupo '{nombre}' {estado}. Permisos asignados: {codenames}."
                )
            )
