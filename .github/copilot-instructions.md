# Instrucciones para Copilot

- **Stack:** Django 5.2 en Docker Compose (`compose.yaml`), PostgreSQL como base de datos habitual y SQLite disponible mediante `DATABASE_URL`; autenticación con `django-allauth`; configuración de entorno con `environs`; correo SMTP, incluido OCI Email Delivery.
- **Antes de implementar cada reto**, consulta `_docs/enunciado_practica11.txt` y los apuntes aplicables de `_docs/material1.txt` a `_docs/material7.txt`. Sigue las convenciones y versiones de configuración que indican los materiales.
- Mantén los cambios acotados y compatibles con la estructura, plantillas y convenciones existentes. No rompas funcionalidad ni pruebas existentes; añade pruebas enfocadas cuando el cambio introduzca o corrija comportamiento.
- Lee configuración y credenciales desde variables de entorno con `environs`. No escribas secretos en el código ni los incluyas en Git. Mantén `.env` privado; documenta nombres de variables sin valores secretos en `.env.ejemplo`. Conserva el backend de consola como opción de desarrollo y usa SMTP/OCI solo mediante configuración de entorno.
- Después de cada cambio, ejecuta las pruebas dentro del contenedor con `docker compose exec web python manage.py test` y corrige cualquier regresión antes de terminar.
