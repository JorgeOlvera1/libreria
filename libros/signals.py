from django.core.cache import cache
from django.core.cache.utils import make_template_fragment_key
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Libro, Resena


@receiver(post_save, sender=Libro)
@receiver(post_delete, sender=Libro)
@receiver(post_save, sender=Resena)
@receiver(post_delete, sender=Resena)
def invalidar_lista_libros(**kwargs):
    cache.delete(make_template_fragment_key("lista_libros"))
