# Diagnóstico de vulnerabilidades y fortalecimiento del control de acceso en un asistente virtual farmacéutico: caso de estudio FarmaLuz

**Reevaluación del repositorio `asistente_botchat-master`**

**Fecha:** 28 de noviembre de 2026  
**Objeto analizado:** Repositorio `asistente_botchat-master` (asistente "Luzy", Django 5.2, despliegue Vercel)  
**Enfoque:** Seguridad de aplicaciones web / protección de datos personales y de salud  
**Tipo de análisis:** Estático (lectura de código, configuración, migraciones y pruebas) + verificación externa de dependencias  
**Estado:** No se modificó código ni se ejecutó la aplicación. El informe anterior (`Analisis_Riesgo_FarmaLuz.md`, repo `main`) se conserva sin cambios.

---

## Resumen ejecutivo

El repositorio nuevo **corrige los tres riesgos críticos del análisis anterior**: ya se verifica la contraseña con `check_password()`, las contraseñas se almacenan con `make_password()`, el `SECRET_KEY` se exige por entorno, `DEBUG` por defecto es `False`, no hay base de datos con datos reales versionada, y se añadieron CAPTCHA, timeout de sesión, bitácora de auditoría y 876 líneas de pruebas.

**Ya no hay riesgos críticos.** Quedan **7 riesgos altos**, 7 medios y 1 bajo. Los más importantes son: (1) dos endpoints JSON siguen con `@csrf_exempt` aunque el frontend sí envía el token; (2) la identidad del superadministrador sigue siendo una constante escrita en el código y el rol se decide desde un valor de sesión; (3) el token de recuperación viaja en la URL y se imprime en logs junto a cédula y correo, sin un registro real de consumo de un solo uso; (4) `MIGRATION_MODULES = {}` desactiva las migraciones justo cuando el despliegue ejecuta `manage.py migrate`; y (5) las dependencias no fijan parche de Django y arrastran `django-simple-chatbot==0.0.9` sin mantenimiento desde 2021.

La estrategia mantiene las fases **P0 (contención), P1 (endurecimiento) y P2 (defensa en profundidad)**, con indicadores verificables.

---

## 0. Qué mejoró respecto al repositorio anterior

| Control | `asistente_botchat-main` (anterior) | `asistente_botchat-master` (actual) | Estado |
|---|---|---|---|
| Verificación de contraseña | `Clientes.objects.filter(cedula=...).first()`; el hash no se comprobaba | `check_password(password, cliente.password)` en `views.py:957` | ✅ Corregido |
| Almacenamiento de contraseña | Campo sin uso real / credenciales demo en claro | `make_password()` en registro (`:1029`), cambio (`:1167`) y reset (`:1429`) | ✅ Corregido |
| `SECRET_KEY` y `DEBUG` | Valor inseguro embebido, `DEBUG=True` por omisión | `config('SECRET_KEY')` fail-fast, `DEBUG=False` por omisión (`settings.py:34-35`) | ✅ Corregido |
| Datos reales versionados | Archivo `nombre_de_tu_base_datos` con PII y sesión activa | No se encontraron archivos `.db` / `.sqlite3` / `.sqlite` en el repo | ✅ Corregido |
| CAPTCHA | Ausente | `django-simple-captcha` en login, registro y recuperación | ✅ Corregido |
| Recuperación de contraseña | Sin flujo seguro | `secrets.token_urlsafe(32)` + `signing.dumps(salt='password-reset', max_age=24 h)` | ⚠️ Parcial |
| Timeout de sesión | Ausente | `CustomSessionTimeoutMiddleware` (8 min + 30 s de gracia) | ✅ Corregido |
| Panel administrativo | `/admin/` predeterminado | `/secret-admin/` (`urls.py:23`) | ✅ Mejora menor |
| Cabeceras de seguridad | Ausentes | CSP, HSTS, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` (solo con `DEBUG=False`) | ⚠️ Parcial |
| Auditoría | `chat/admin.py` vacío | Modelo `BitacoraSuperadmin` y registro de acciones | ✅ Corregido parcialmente |
| Pruebas | `chat/tests.py` vacío | 876 líneas, ~30 pruebas funcionales y de seguridad | ✅ Corregido |
| CSRF | Desactivado en un endpoint | Sigue desactivado en **dos** endpoints (`:1239`, `:1475`) | ⚠️ Sin corregir |
| Dependencias | `Django==5.2.14` | `Django==5.2` (sin parche fijo) + chatbot `0.0.9` de 2021 | ⚠️ Parcial |
| Migraciones | — | `MIGRATION_MODULES = {}` (`settings.py:154`) | ⚠️ Riesgo nuevo |

> Nota: el cambio de `/admin/` a `/secret-admin/` reduce el ruido de escaneo automatizado, pero **no es un control de seguridad**; la protección real debe estar en la autenticación y autorización.

---

## 1. Alcance y activos a proteger

| Activo | Descripción | Sensibilidad |
|---|---|---|
| Identidad y credenciales | Cédulas, hashes PBKDF2, tokens de reset, sesiones | Alta |
| Datos personales y de salud | `cedula`, `correo`, `direccion`, `n_telefono`, `patologia`, `fecha_nacimiento` | Muy alta |
| Conversaciones | Mensajes persistidos en `ChatMessage` y visibles en el panel admin | Muy alta |
| Rol de superadministrador | `SUPERADMIN_CEDULA`, `session['user_type']`, `BitacoraSuperadmin` | Muy alta |
| Secretos y configuración | `SECRET_KEY`, `EMAIL_HOST_PASSWORD`, `DATABASE_URL`, CSP/HSTS | Alta |
| Disponibilidad | Endpoints de chat, API pública y panel | Media |
| Cumplimiento legal | Protección de datos personales y de salud | Muy alta |

**Fuentes revisadas:** `chat/views.py`, `chat/models.py`, `chat/forms.py`, `chat/constants.py`, `chat/middleware.py`, `chat/urls.py`, `chat/tests.py`, `chat/migrations/0002_clientes_password.py`, plantillas y JS de `chat/static/chat/js/`, `asistente_virtual/settings.py`, `asistente_virtual/urls.py`, `requirements.txt`, `vercel.json`, `vercel-start.sh`, `README.md`.  
**Fuentes externas:** notas de seguridad de Django 5.2.19/5.2.20 (03/11/2026) y metadatos de PyPI para `django-simple-chatbot==0.0.9`.

---

## 2. Metodología

Se conserva el modelo cualitativo del análisis anterior:

> **Riesgo = Probabilidad (P) × Impacto (I)**, con P e I en escala de 1 (bajo) a 5 (alto).

| Rango | Nivel | Interpretación |
|---|---|---|
| 1–4 | Bajo | Aceptable con monitoreo |
| 5–9 | Medio | Requiere control planificado |
| 10–16 | Alto | Requiere mitigación prioritaria |
| 17–25 | Crítico | Requiere contención inmediata |

**Estrategias:** evitar, mitigar, transferir o aceptar con compensación.  
**Marco de referencia:** OWASP Top 10 (2021).  
**Criterio de evidencia:** solo se califica como riesgo verificable lo que aparece en código/configuración; las condiciones de explotación se describen explícitamente para no sobreestimar.

---

## 3. Registro de riesgos

| ID | Riesgo / amenaza | Evidencia en el repositorio | OWASP | P | I | Nivel | Estrategia |
|---|---|---|---|---:|---:|---|---|
| N-01 | CSRF desactivado en endpoints que escriben estado | `@csrf_exempt` en `enviar_mensaje` (`views.py:1239`) y `borrar_conversacion` (`:1475`). El JS envía `X-CSRFToken`, pero el servidor no lo valida | A01 | 4 | 4 | **16 Alto** | Mitigar |
| N-02 | Identidad de superadmin codificada y auto-provisionada | `SUPERADMIN_CEDULA = 'SuperAdminFarmaLuz'` (`constants.py:1`), visible también en `login.js`; `_is_admin_session()` confía en `session['user_type']` + esa cédula (`:802`); `_ensure_superadmin_exists()` crea la cuenta en tiempo de login con `password=''` (`:101-111`, migración `0002`) | A01 / A07 | 3 | 5 | **15 Alto** | Mitigar |
| N-03 | Token de reset filtrado y reutilizable | `print('🔗 Enlace:', reset_url)` (`:246`), `print('Token recibido…')`, `print('Token decodificado…')`, `print('Cliente encontrado: {cedula} - {correo}')` (`:1372-1399`); token en la URL `/chat/reset/<token>/`; no hay tabla de consumo y el reuso se "detecta" por el error `'No ":" found in value'` (`:1447`) | A02 / A09 | 3 | 4 | **12 Alto** | Mitigar |
| N-04 | Dependencias sin fijar y librería abandonada | `Django==5.2` (`requirements.txt:1`) no fija parche; la rama publicó 5.2.19 con 5 CVE y 5.2.20 posterior; `django-simple-chatbot==0.0.9` sin release desde 2021-05-02 y declara soporte Django 2.2–3.2 / Python 3.7–3.9 | A06 | 3 | 4 | **12 Alto** | Mitigar |
| N-05 | Migraciones desactivadas en despliegue | `MIGRATION_MODULES = {}` (`settings.py:154`) mientras `vercel-start.sh:6` ejecuta `python manage.py migrate`; la migración `0002_clientes_password.py` que crea `clientes.password` nunca se aplica | A05 | 3 | 4 | **12 Alto** | Mitigar |
| N-06 | API del chatbot pública y sin límite | `path('api/chatbot/', SimpleChatbot.as_view())` (`urls.py:26`), sin autenticación, throttling ni longitud máxima | A01 / A04 | 3 | 4 | **12 Alto** | Mitigar |
| N-07 | Exposición de detalles técnicos al cliente y a logs | `JsonResponse({'error': str(e)})` en `enviar_mensaje` (`:1306`) y `borrar_conversacion` (`:1507`); `error_message: f'Error: {str(e)}'` (`:1462`); `print(str(e))` y `traceback.print_exc()` en varios puntos | A05 | 3 | 3 | **9 Medio** | Mitigar |
| N-08 | HSTS incoherente con preload | `SECURE_HSTS_SECONDS = 86400` con `SECURE_HSTS_PRELOAD = True` e `INCLUDE_SUBDOMAINS` (`settings.py:213-215`). Preload exige ≥ 31 536 000 s; además `SECURE_PROXY_SSL_HEADER` confía en `X-Forwarded-Proto` | A05 | 2 | 3 | **6 Medio** | Mitigar |
| N-09 | CSP debilitado por `unsafe-inline` y CDN externos | `style-src` con `'unsafe-inline'`, `fonts.googleapis.com`, `cdnjs.cloudflare.com`; `connect-src` incluye los mismos dominios (`settings.py:220-248`) | A03 / A05 | 2 | 3 | **6 Medio** | Mitigar |
| N-10 | PII innecesaria en sesión y panel | `request.session['cliente_summary']` guarda nombre + cédula (`:975`, helper `:767-771`); el panel muestra cédula, dirección y patología de los clientes | A02 | 3 | 3 | **9 Medio** | Mitigar |
| N-11 | Sin control de volumen en mensajes | `enviar_mensaje` solo valida `mensaje.strip()` (`:1267`); no hay longitud máxima, rate limit por cédula/IP ni límite de consultas `icontains` | A04 | 4 | 3 | **12 Alto** | Mitigar |
| N-12 | Registro con cédula duplicada | `Clientes.objects.create(cedula=...)` (`:1019`) en lugar de `get_or_create`; una cédula ya existente produce `IntegrityError` (500) y permite enumerar clientes | A04 | 3 | 2 | **6 Medio** | Mitigar |
| N-13 | Auditoría incompleta | `BitacoraSuperadmin` cubre login, bloqueo, ocultar chat y logout, pero no registra quién consultó cada conversación ni desde qué IP; no hay retención definida | A09 | 3 | 3 | **9 Medio** | Mitigar |
| N-14 | XSS residual por renderizado manual | `escapeHtml()` existe y se aplica en `chat.js` y `admin_dashboard.js`, pero se sigue usando `innerHTML` y `formatMessage()` (`:10-12`); cualquier nuevo `|safe` o Markdown sin sanitizar reintroduce XSS | A03 | 2 | 3 | **6 Medio** | Aceptar con control |
| N-15 | Inyección SQL | El ORM parametriza las consultas; no se detectó concatenación de SQL con entrada del usuario | A03 | 1 | 4 | **4 Bajo** | Aceptar |

**Distribución:** 0 críticos · 7 altos · 7 medios · 1 bajo.  
Frente al informe anterior: **3 críticos → 0**, **8 altos → 7 altos** (con naturaleza distinta: de fallos de autenticación a controles incompletos).

---

## 4. Estrategia de mitigación

### P0 — Contención inmediata (días 1–7)

#### 4.1 Restaurar la validación CSRF (N-01)

Quitar los decoradores; el frontend ya envía `X-CSRFToken`, así que el cambio es compatible.

```python
# chat/views.py
# @csrf_exempt   -> eliminar en enviar_mensaje (línea 1239)
# @csrf_exempt   -> eliminar en borrar_conversacion (línea 1475)
```

Comprobar que `fetch()` use `credentials: 'same-origin'` y que `CSRF_COOKIE_SECURE = True` + `CSRF_TRUSTED_ORIGINS` estén activos en producción. Añadir una prueba con `Client(enforce_csrf_checks=True)` que espere **403** si falta el token.

#### 4.2 Reparar el ciclo de despliegue y fijar dependencias (N-04, N-05)

```python
# asistente_virtual/settings.py
# Eliminar: MIGRATION_MODULES = {}
```

```txt
# requirements.txt
Django==5.2.20        # o el último parche de la rama 5.2
django-csp==4.0
django-simple-captcha==0.6.2
# django-simple-chatbot==0.0.9  -> reemplazar por fork interno o módulo propio
```

Aislar o sustituir `simple_chatbot`: hoy es una dependencia sin mantenimiento declarada para Django ≤ 3.2. Si no se puede quitar de inmediato, fijar commit propio del fork y añadir `pip-audit` como gate de CI.

#### 4.3 Sacar la identidad de administrador del código (N-02)

1. Sustituir `SUPERADMIN_CEDULA` por un campo `role` en `Clientes` o un grupo de Django, con valores desde BD.
2. Eliminar el texto "Cuenta de superadministrador" de `login.js`.
3. Prohibir que `_ensure_superadmin_exists()` cree cuentas durante un request de login. El bootstrap debe hacerse únicamente mediante un management command:

```python
# manage.py createsuperadmin (lector de variables de entorno, nunca hardcoded)
User = get_user_model()
User.objects.create_superuser(
    username=os.environ['SUPERADMIN_USERNAME'],
    email=os.environ['SUPERADMIN_EMAIL'],
    password=os.environ['SUPERADMIN_PASSWORD'],
)
```

4. Derivar el rol de la BD en cada request (no solo de `session['user_type']`) o firmar la sesión con `django.contrib.auth`.

---

### P1 — Endurecimiento (semanas 2–4)

#### 4.4 Recuperación de contraseña de un solo uso (N-03)

Modelo mínimo:

```python
class PasswordResetToken(models.Model):
    cliente = models.ForeignKey(Clientes, on_delete=models.CASCADE)
    token_hash = models.CharField(max_length=64, unique=True)  # hash SHA-256
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)
```

- Guardar solo el hash del token; el enlace contiene el valor en claro una única vez.
- Al confirmar: verificar `used_at is None` y `now - created_at <= 15 min`, marcar `used_at` en la misma transacción (`select_for_update()`).
- No reenviar el token en la URL de vuelta; usar `POST` desde el formulario.
- Sustituir todos los `print(...)` y `traceback.print_exc()` por `logger` sin PII:

```python
logger.warning('reset_token_used', extra={'cliente_id': cliente.cliente_id})  # sin cédula/correo/token
logger.exception('reset_failed')  # solo en logging interno, nunca en la respuesta
```

#### 4.5 Respuestas genéricas ante errores (N-07)

```python
except Exception:
    logger.exception('enviar_mensaje_failed')
    return JsonResponse({'error': 'No fue posible procesar la solicitud.', 'success': False}, status=500)
```

Aplicar el mismo patrón en `borrar_conversacion` y `password_reset_confirm`. Nunca devolver `str(e)`.

#### 4.6 Límites y API (N-06, N-11)

- Longitud máxima del mensaje: 2 000 caracteres, validada con un `forms.CharField(max_length=2000)` o `cleaned_data`.
- Throttling por cédula y por IP con `django-ratelimit` (p. ej. 20 mensajes/minuto).
- `api/chatbot/`: exigir autenticación de cliente o, como mínimo, aislarla con rate limit estricto y WAF.
- Limitar `icontains` a longitudes razonables y mantener `PRODUCT_LIST_LIMIT` / `SUGGESTION_SCAN_LIMIT`.

#### 4.7 HSTS y cabeceras (N-08)

```python
SECURE_HSTS_SECONDS = 31_536_000
SECURE_HSTS_PRELOAD = True
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
```

Verificar que Vercel sobrescribe `X-Forwarded-Proto`; si el header pudiera llegar del cliente, eliminar `SECURE_PROXY_SSL_HEADER`. Validar con `python manage.py check --deploy`.

---

### P2 — Defensa en profundidad (1–3 meses)

#### 4.8 CSP estricto (N-09)

- Eliminar `'unsafe-inline'` de `style-src` mediante hashes o nonces.
- Alojar fuentes y librerías localmente (o fijar `integrity=` + `crossorigin=`), y quitar CDN de `connect-src`.
- Añadir `upgrade-insecure-requests`.

#### 4.9 Minimizar PII (N-10)

- En sesión guardar solo `cliente_id`, `cliente_nombre` y `user_type`.
- Eliminar `cliente_summary` con cédula (`views.py:975`, helper `:767`).
- En el panel, mostrar cédula y patología solo al superadmin y con registro en bitácora (ver 4.10).

#### 4.10 Auditoría de acceso a conversaciones (N-13)

Registrar cada consulta del panel: `superadmin_id`, `conversation_key`, `action`, `ip`, `timestamp`. Definir retención (p. ej. 180 días), cifrado en reposo y revisión periódica de `BitacoraSuperadmin`.

#### 4.11 Pruebas y escaneo en CI (N-04, N-01, N-03)

Añadir al pipeline:

```bash
python manage.py check --deploy
python manage.py test chat
pip-audit -r requirements.txt
bandit -r chat asistente_virtual -ll
```

Incluir pruebas específicas de: CSRF en los dos endpoints, reuso de token de reset, contraseña débil rechazada, cédula duplicada, y límites de mensaje.

#### 4.12 XSS y registro (N-14)

Migrar de `innerHTML` a `textContent` / `createElement` donde sea posible; si se admite Markdown, sanitizar con DOMPurify antes de insertar. Revisar cada uso de `|safe` en plantillas.

---

## 5. Indicadores de verificación

| Indicador | Meta | Cómo verificarlo |
|---|---|---|
| Endpoints con `@csrf_exempt` | 0 | `grep -R "csrf_exempt" chat/` |
| Riesgos críticos | 0 | Matriz de esta sección |
| `python manage.py check --deploy` | 0 advertencias | CI |
| `pip-audit` | 0 vulnerabilidades altas/críticas | CI |
| `print(` / `traceback.print_exc()` en `chat/views.py` | 0 | `grep -n "print(\|traceback" chat/views.py` |
| Tokens de reset reutilizables | 0 | Prueba automatizada de doble uso |
| Tiempo de vida del token de reset | ≤ 15 min | Configuración + prueba |
| `SECURE_HSTS_SECONDS` | ≥ 31 536 000 | `settings.py` |
| `MIGRATION_MODULES` | No presente | `grep -n MIGRATION_MODULES` |
| Dependencia `django-simple-chatbot` | Fork propio o eliminada | `requirements.txt` |
| Identidad de superadmin en código/JS | 0 ocurrencias | `grep -R SuperAdminFarmaLuz` |
| Pruebas nuevas de seguridad | ≥ 8 | `python manage.py test chat` |
| PII en la sesión | Solo `cliente_id` y `cliente_nombre` | Inspección de `login_view` |
| Cobertura OWASP A01–A09 | 100 % mitigado o aceptado | Matriz revisada en cada sprint |

---

## 6. Conclusión

El repositorio `master` representa un avance sustancial: el control de acceso ya no es simulado y los secretos/configuración ya no están expuestos en el código. El trabajo pendiente ya no es "apagar incendios" sino **completar los controles a medio camino**: CSRF, ciclo de migraciones, manejo del token de recuperación y gobierno de la identidad de administrador. Con las fases P0 y P1 ejecutadas, el sistema quedaría en una postura adecuada para un proyecto de investigación universitaria que maneja datos de salud, y la P2 lo alinearía con buenas prácticas de producción.

**Recomendación de título para el artículo:** *"Diagnóstico de vulnerabilidades y fortalecimiento del control de acceso en un asistente virtual farmacéutico: caso de estudio FarmaLuz"*.

---

### Referencias consultadas

- Django Software Foundation. *Django 5.2.19 release notes* (3 de noviembre de 2026): cinco incidencias de seguridad, cuatro de severidad baja y una moderada. https://docs.djangoproject.com/en/5.2/releases/5.2.19/
- Django Software Foundation. *Security releases issued: 6.1.3, 6.0.10 and 5.2.19*. https://www.djangoproject.com/weblog/2026/nov/03/security-releases/
- PyPI. *django-simple-chatbot 0.0.9* (última publicación 2 de mayo de 2021; requisitos Django 2.2–3.2). https://pypi.org/project/django-simple-chatbot/
- OWASP Foundation. *OWASP Top 10:2021*. https://owasp.org/Top10/
