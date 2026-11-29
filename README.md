# Asistente Virtual FarmaLuz

Sistema Django para registro de pacientes, acceso, chat con Lucy y panel de superadministración.

## Requisitos

- Python 3.12 (mismo runtime configurado en Vercel)
- Un entorno virtual para desarrollo
- SQLite en local o PostgreSQL/Supabase en producción

## Instalación local

1. Crear y activar un entorno virtual.
2. Copiar `.env.example` a `.env` y establecer un `SECRET_KEY` local.
3. Instalar dependencias:

```bash
pip install -r requirements.txt
```

4. Crear tablas y ejecutar migraciones:

```bash
python manage.py migrate
```

5. Si necesitas el panel de superadministración, configura `FARMALUZ_SUPERADMIN_CEDULA` y `FARMALUZ_SUPERADMIN_PASSWORD` en `.env` y ejecuta:

```bash
python manage.py createsuperadmin
```

6. Levantar el servidor:

```bash
python manage.py runserver
```

Abrir `http://127.0.0.1:8000/`.
La ruta raíz redirige al acceso.

## Base de datos

En local, `.env.example` configura SQLite. En producción, configura `DATABASE_URL` con la cadena PostgreSQL de Supabase. También se aceptan las variables `POSTGRES_HOST`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_NAME` y `POSTGRES_PORT`.

No se incluye una cuenta de demostración ni se crea un superadministrador durante el inicio de sesión.

## Despliegue en Vercel

`vercel.json` usa Python 3.12 y ejecuta `vercel-start.sh`, que instala `requirements.txt`, aplica migraciones, crea el superadministrador solo cuando se configuran sus variables de entorno y recolecta los estáticos. El aprovisionamiento automático no altera una cuenta existente.

Configura en Vercel, como mínimo:

```env
SECRET_KEY=<clave-larga-aleatoria>
DEBUG=False
DATABASE_URL=<cadena-postgresql-de-supabase>
ALLOWED_HOSTS=<dominio-de-produccion>
CSRF_TRUSTED_ORIGINS=https://<dominio-de-produccion>
PUBLIC_URL=https://<dominio-de-produccion>
FARMALUZ_SUPERADMIN_CEDULA=<identificador-del-superadmin>
FARMALUZ_SUPERADMIN_PASSWORD=<contraseña-segura>
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False
EMAIL_HOST_USER=<cuenta-smtp>
EMAIL_HOST_PASSWORD=<contraseña-de-aplicacion-smtp>
DEFAULT_FROM_EMAIL=<remitente>
```

En Gmail, `EMAIL_HOST_PASSWORD` debe ser una contraseña de aplicación. No guardes credenciales en Git. Antes del primer despliegue con migraciones habilitadas, haz una copia de seguridad de Supabase y revisa `django_migrations` y las columnas reales. Si las tablas existentes ya representan el estado hasta `chat.0008`, registra ese estado una sola vez antes del despliegue:

```bash
python manage.py migrate chat 0008 --fake
python manage.py migrate
```

No uses `--fake` si la base está vacía o le faltan cambios históricos: en esos casos ejecuta solo `python manage.py migrate` para que se apliquen. Las tablas de catálogo `productos`, `almacen` y categorías siguen enlazadas al esquema existente.

## Seguridad y recuperación de contraseña

Las recuperaciones usan tokens de un solo uso, almacenados como SHA-256 y válidos durante 15 minutos. El cliente necesita JavaScript para extraer el token del fragmento del enlace y enviarlo en el POST protegido por CSRF. Las credenciales y los tokens no se escriben en los logs.

El panel administrativo valida el rol en la base de datos. Si la cuenta todavía no existe, el primer inicio de sesión la aprovisiona únicamente cuando la cédula y contraseña coinciden con `FARMALUZ_SUPERADMIN_CEDULA` y `FARMALUZ_SUPERADMIN_PASSWORD`. La creación no modifica cuentas preexistentes ni sobrescribe cambios de contraseña del panel. Para sincronizar explícitamente una cuenta existente con las variables de entorno, ejecuta `python manage.py createsuperadmin` de forma manual; el despliegue usa `--create-only`.

Los archivos `.env` y la base de datos local no deben subirse al repositorio.
