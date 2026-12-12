# Librería

Aplicación web desarrollada con Django y PostgreSQL. El proyecto se ejecuta en contenedores con Docker Compose.

## Requisitos

- Docker Desktop con Docker Compose.
- Git para clonar el repositorio.

## Obtener el proyecto

```powershell
git clone https://github.com/JorgeOlvera1/libreria.git
Set-Location libreria
```

## Preparar el entorno

Desde la carpeta del proyecto, crea tu archivo `.env` a partir de la plantilla:

```powershell
Copy-Item .env.ejemplo .env
```

`SECRET_KEY` es la única variable obligatoria para que Django arranque. Genera una clave nueva dentro de la imagen del proyecto:

```powershell
docker compose run --rm --no-deps web python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Copia el resultado y reemplaza `SECRET_KEY=` en tu archivo `.env`. No compartas ni subas `.env` al repositorio. La plantilla incluye valores de desarrollo para las demás variables; las credenciales de los proveedores sociales y del correo real son opcionales.

## Construir e iniciar los contenedores

```powershell
docker compose up -d --build
```

Por defecto, la aplicación queda disponible en <http://localhost:8000>. Puedes cambiar el puerto publicado editando `PUERTO` en `.env`; el contenedor seguirá escuchando internamente en el puerto `8000`.

## Preparar la base de datos

Aplica las migraciones dentro del contenedor web:

```powershell
docker compose exec web python manage.py migrate
```

## Ejecutar las pruebas

```powershell
docker compose exec web python manage.py test
```

Para detener los contenedores:

```powershell
docker compose down
```
