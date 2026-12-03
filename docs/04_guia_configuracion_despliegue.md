# Guía Práctica de Configuración y Despliegue (`clubspinning.online` en Neubox Reseller, Meta API y Windows)

> **Propósito del documento:** Guía técnica paso a paso para poner en producción el sitio WordPress de `clubspinning.online` dentro de un **Hosting Reseller en Neubox (WHM / cPanel)**, habilitar la publicación segura vía **WordPress REST API**, configurar el **System User Token en Meta Business Portfolio (Graph API `v25.0`)** para Facebook e Instagram, y ejecutar la automatización local en **Windows con Python 3.13** (`automation.cli`) sin scripts `.ps1` bloqueados ni exposición de secretos.
>
> **Requisitos cubiertos:** Requerimiento R2 (despliegue compatible con hosting reseller Neubox), Criterio de Aceptación AC3 y Feature F4.

---

## Arquitectura General del Despliegue

```text
[PC Windows 11/10 — Python 3.13 + Task Scheduler (sin .ps1)]
   │  Lee `.env` (secretos) + `config/*.json`
   ├──► 1. `POST https://clubspinning.online/wp-json/wp/v2/media` (JPEG <= 8 MB -> HTTPS `source_url`)
   ├──► 2. `POST https://clubspinning.online/wp-json/wp/v2/posts` (Artículo `draft`/`publish` cada 2–3 días)
   │         └── Alojado en cPanel aislado dentro de WHM Reseller Neubox (AutoSSL + Cron real + SMTP externo)
   └──► 3. Meta Graph API `v25.0` (System User Token)
             ├── Instagram: `/{ig-user-id}/media` + `/{ig-user-id}/media_publish` (usa `source_url` HTTPS)
             └── Facebook Page: `/{page-id}/feed|photos|videos` (con Open Graph desde `clubspinning.online`)
```

---

## Fase 1: Configuración en WHM y cPanel (Hosting Reseller Neubox)

### 1.1 Paquete Dedicado en WHM y Cuenta cPanel Aislada

Nunca mezcles `clubspinning.online` dentro de la cuenta cPanel de otro cliente del reseller. El aislamiento protege la cuota de inodos, procesos PHP y seguridad.

1. Ingresa a **WHM (`https://tu-servidor-neubox:2087`)**.
2. Ve a **Packages > Add a Package** y crea un paquete dedicado (ejemplo: `clubspinning_ligero`):
   - Asigna cuotas explícitas de disco, ancho de banda, bases de datos y cuentas de correo (evita marcar *Unlimited* si deseas control preventivo).
3. Ve a **Account Functions > Create a New Account**:
   - **Domain:** `clubspinning.online`
   - **Username:** identificador corto exclusivo (en los ejemplos siguientes se representa como `USUARIO_CPANEL`).
   - **Package:** `clubspinning_ligero`
4. Accede después al **cPanel** exclusivo de esa cuenta (`https://clubspinning.online:2083`) y verifica en la barra lateral **Statistics** el tope exacto de **File Usage / Inodes** asignado por tu plan Neubox (típicamente ~250,000 a 300,000 inodos).

### 1.2 Zona DNS y Certificado AutoSSL (HTTPS Obligatorio)

WordPress **desactiva las Application Passwords cuando el sitio no corre bajo HTTPS válido** (`is_ssl() == false`).

1. Apunta los DNS (*Nameservers* o registro `A`) de `clubspinning.online` hacia la IP de tu cuenta WHM/cPanel en Neubox y confirma que existan registros **SPF, DKIM y DMARC** en **cPanel > Email > Email Deliverability**.
2. En **cPanel > Security > SSL/TLS Status**, selecciona `clubspinning.online` y `www.clubspinning.online` y pulsa **Run AutoSSL** para emitir el certificado gratuito de Let's Encrypt / cPanel SSL.
3. En **cPanel > Domains**, activa **Force HTTPS Redirect** una vez emitido el certificado.

### 1.3 MultiPHP (`8.2` o `8.3`), Extensión `sodium` y Límites INI

1. Entra a **cPanel > Software > MultiPHP Manager** (o **Select PHP Version** según tu nodo Neubox) y asigna **PHP `8.2`** o **`8.3`** a `clubspinning.online`.
2. Confirma que estén habilitadas las extensiones: **`sodium`**, `curl`, `gd` / `imagick`, `mbstring`, `zip` y `opcache`.
   - *Por qué `sodium` es crítica:* sin `sodium`, WordPress cae a un respaldo en PHP puro para verificar contraseñas de aplicación que puede devolver errores `401` bajo OPcache/JIT.
3. En **cPanel > Software > MultiPHP INI Editor**, ajusta como mínimo:
   - `memory_limit`: `256M` (o `512M` si el plan lo permite)
   - `upload_max_filesize`: `64M`
   - `post_max_size`: `64M`
   - `max_execution_time`: `180`

### 1.4 Instalación Limpia de WordPress, Permalinks y `wp-config.php`

1. Instala WordPress limpio desde **cPanel > Softaculous** (o **WP-CLI** por SSH si tu plan lo habilita) sobre la raíz `/home/USUARIO_CPANEL/public_html`, **sin marcar paquetes de plugins o demos preinstalados**.
2. En **WP Admin > Ajustes > Enlaces permanentes**, selecciona **Nombre de la entrada** (`/%postname%/`) — obligatorio para que `/wp-json/` y las URLs canónicas de artículos funcionen limpiamente.
3. Edita `/home/USUARIO_CPANEL/public_html/wp-config.php` (mediante **cPanel > File Manager**) y agrega antes de la línea `/* That's all, stop editing! */`:

```php
define( 'DISABLE_WP_CRON', true );
define( 'WP_POST_REVISIONS', 3 );
```

- `DISABLE_WP_CRON = true`: evita que las publicaciones programadas (`status: future`) fallen con *Missed schedule* cuando el sitio aún tiene pocas visitas nocturnas.
- `WP_POST_REVISIONS = 3`: evita crecimiento descontrolado de la base de datos al editar borradores cada 2–3 días.

### 1.5 Cron Job Real en cPanel (Cada 15 o 30 Minutos)

1. Ve a **cPanel > Advanced > Cron Jobs**.
2. Configura la frecuencia **Cada 15 minutos** (`*/15 * * * *`) o **Cada 30 minutos** (`*/30 * * * *`).
   - *Regla de Neubox:* nunca configures intervalos menores a 5 minutos (`* * * * *` incumple políticas de hosting compartido/reseller).
3. Comando exacto (sustituyendo `USUARIO_CPANEL` por tu usuario real de cPanel):

```bash
/usr/bin/php /home/USUARIO_CPANEL/public_html/wp-cron.php >/dev/null 2>&1
```

- *Por qué `>/dev/null 2>&1` es obligatorio:* sin esta redirección, cada ejecución envía un correo interno a la cuenta del cPanel y llena rápidamente la cuota de inodos y disco.

### 1.6 Verificación de Servidor Web (`LiteSpeed` vs `Apache`) y Stack Ligero

Antes de instalar cualquier plugin de caché, verifica qué servidor HTTP entrega realmente tu nodo en Neubox usando **`curl.exe`** (funciona igual en **CMD** y **Windows PowerShell** para consultas sin cuerpo JSON):

```cmd
curl.exe -I https://clubspinning.online
```

- Si la respuesta incluye `Server: LiteSpeed`, instala **LiteSpeed Cache** (con optimización básica de página y WebP, sin habilitar filtros agresivos que rompan `/wp-json/`).
- Si la respuesta muestra `Server: Apache` (o no menciona LiteSpeed), instala **WP Super Cache** (o **W3 Total Cache**) en modo simple.

**Stack máximo recomendado (6 a 8 plugins esenciales, cero constructores pesados):**
- **Tema:** **GeneratePress**, **Kadence** o **Astra** (versión gratuita ligera compatible con bloques nativos de Gutenberg).
- **SEO + Open Graph + Schema `ExerciseGym`:** **Rank Math** o **Yoast SEO**.
- **Caché:** **LiteSpeed Cache** o **WP Super Cache** (según cabecera `Server:`).
- **Correo transaccional:** **WP Mail SMTP** (ver sección 1.7).
- **Optimización WebP para web:** **Converter for Media** o módulo WebP ligero (recordando conservar JPEG `< 8 MB` para las imágenes destinadas a Meta Graph API).
- **Seguridad básica:** **Wordfence** (o **Limit Login Attempts Reloaded**).
- **Respaldos fuera del servidor:** **UpdraftPlus** configurado hacia **Google Drive** o **Amazon S3** (**nunca** dejes respaldos ZIP almacenados en `wp-content/updraft/` dentro de cPanel).

### 1.7 Higiene Estricta de Inodos (< 300,000) y Correo Externo (`WP Mail SMTP`)

- **Control de inodos:**
  - En **WP Admin > Ajustes > Medios**, establece en `0` los tamaños intermedios innecesarios si tu tema no los usa, para no multiplicar archivos por cada fotografía subida.
  - **Prohibido subir videos `.mp4` o `.mov`** a WordPress; usa embeds externos de YouTube (`youtube-nocookie.com`) o Instagram Reels.
  - Limpia mensualmente correos en cPanel Webmail (papelera/enviados) para que IMAP no consuma inodos.
- **Correo saliente (límite típico de Neubox ~300 correos/hora y ~35 rebotes/hora):**
  - Configura **WP Mail SMTP** autenticado con un proveedor transaccional gratuito/económico como **Brevo** o **Amazon SES**. Así evitarás que los avisos del sistema o formularios de clase muestra queden bloqueados por filtros PHP `mail()`.

---

## Fase 2: Preparación y Verificación de WordPress REST API (`clubspinning.online`)

### 2.1 Preservar la Cabecera `Authorization` en `.htaccess`

Bajo entornos CGI / FastCGI / LiteSpeed en cPanel, Apache/LiteSpeed suele eliminar la cabecera HTTP `Authorization` antes de llegar a PHP, provocando errores **`401 Unauthorized` (`rest_not_logged_in`)** o el aviso *"The authorization header is missing"* en Salud del Sitio.

Abre `/home/USUARIO_CPANEL/public_html/.htaccess` y asegúrate de tener **ambas** reglas (`SetEnvIf` arriba de `# BEGIN WordPress` y `RewriteRule` dentro):

```apache
SetEnvIf Authorization "(.*)" HTTP_AUTHORIZATION=$1

# BEGIN WordPress
<IfModule mod_rewrite.c>
RewriteEngine On
RewriteRule .* - [E=HTTP_AUTHORIZATION:%{HTTP:Authorization}]
RewriteBase /
RewriteRule ^index\.php$ - [L]
RewriteCond %{REQUEST_FILENAME} !-f
RewriteCond %{REQUEST_FILENAME} !-d
RewriteRule . /index.php [L]
</IfModule>
# END WordPress
```

### 2.2 Diagnóstico y Whitelist de ModSecurity WAF (Sin Dejarlo Apagado)

Las reglas OWASP de **ModSecurity** en Neubox pueden bloquear con **`403 Forbidden`** las peticiones `POST /wp-json/wp/v2/posts` cuando el cuerpo JSON contiene etiquetas HTML, incrustaciones (`<iframe>`) o determinados parámetros.

Si recibes `403` al probar la creación de borradores:
1. Entra brevemente a **cPanel > Security > ModSecurity**, desactívalo solo para `clubspinning.online` durante **2 minutos** y repite la prueba `POST` para confirmar si la causa es el WAF.
2. **Reactiva ModSecurity inmediatamente** (nunca lo dejes deshabilitado en producción por riesgo de inyección SQL/XSS).
3. Abre un ticket con soporte técnico de Neubox solicitando añadir a la lista blanca (*whitelist*) únicamente la regla disparada, enviando:
   - Dominio: `clubspinning.online`
   - Endpoint afectado: `POST /wp-json/wp/v2/posts` y `POST /wp-json/wp/v2/media`
   - Fecha y hora exacta en **UTC** de la petición bloqueada y tu dirección IP pública.

### 2.3 Desbloquear `facebookexternalhit/1.1` y Hotlink Protection

Para que Facebook genere tarjetas Open Graph limpias e Instagram Graph API descargue tus imágenes JPEG desde `https://clubspinning.online/wp-content/uploads/...`:

1. Ve a **cPanel > Security > Hotlink Protection** y verifica que esté **DESACTIVADO** (o que permita explícitamente `facebook.com`, `instagram.com`, `fbcdn.net` y `clubspinning.online`).
2. Verifica desde Windows con **`curl.exe`** que el rastreador oficial de Meta reciba `HTTP 200` sin bloqueos ni redirecciones erróneas (y verifica compresión `gzip`/`deflate` y etiquetas Open Graph en el primer megabyte de HTML):

```cmd
curl.exe -A "facebookexternalhit/1.1" -I https://clubspinning.online
```

3. Adicionalmente, valida una URL publicada en la herramienta oficial **Meta Sharing Debugger** (`developers.facebook.com/tools/debug/`).

### 2.4 Application Passwords y Pruebas Reales con `curl.exe`

> **Advertencia crítica de Windows PowerShell:** En PowerShell, el comando `curl` sin extensión es un alias de `Invoke-WebRequest` y **falla** con banderas como `-u`, `-X` o `-d`. Usa siempre **`curl.exe`** explícitamente.

1. En **WP Admin > Usuarios > Perfil** (del usuario editor/administrador dedicado para automatización), baja a **Contraseñas de aplicación (Application Passwords)**.
2. Escribe como nombre `clubspinning-automation` y pulsa **Añadir una nueva contraseña de aplicación**. Copia la clave generada de 24 caracteres con espacios (formato de ejemplo: `xxxx xxxx xxxx xxxx xxxx xxxx`).
3. Prueba primero la lectura autenticada de usuario (reemplazando usuario y contraseña de aplicación real):

```cmd
curl.exe -i -u "USUARIO_WP:xxxx xxxx xxxx xxxx xxxx xxxx" https://clubspinning.online/wp-json/wp/v2/users/me
```

**Resultado esperado:** `HTTP/1.1 200 OK` devolviendo un JSON con tu `id` y `name`.

4. Prueba después la creación segura de un **borrador** (`status: "draft"`, sin publicar nada en vivo).

   - **En CMD (`cmd.exe`)** *(sin etiquetas `<p>`/`</p>`: en `cmd.exe`, los caracteres `<` y `>` sin escapar dentro de cadenas con `\"` actúan como operadores de redirección de entrada/salida)*:
     ```cmd
     curl.exe -i -X POST https://clubspinning.online/wp-json/wp/v2/posts -u "USUARIO_WP:xxxx xxxx xxxx xxxx xxxx xxxx" -H "Content-Type: application/json" -d "{\"title\":\"Prueba REST API Club Spinning\",\"status\":\"draft\",\"content\":\"Verificacion de publicacion via REST API.\"}"
     ```
   - **En PowerShell (usando el token de parada de análisis `--%` para que PowerShell no elimine las comillas escapadas `\"` del JSON ni dispare `400 rest_invalid_json`):**
     ```powershell
     curl.exe --% -i -X POST https://clubspinning.online/wp-json/wp/v2/posts -u "USUARIO_WP:xxxx xxxx xxxx xxxx xxxx xxxx" -H "Content-Type: application/json" -d "{\"title\":\"Prueba REST API Club Spinning\",\"status\":\"draft\",\"content\":\"<p>Verificacion de publicacion via REST API.</p>\"}"
     ```

**Resultado esperado:** `HTTP/1.1 201 Created` con `"status":"draft"` en la respuesta JSON. Luego borra esa entrada de prueba desde WP Admin.

---

## Fase 3: Meta Business Portfolio, System User Token y Vinculación IG/FB (`v25.0`)

Para que la automatización no se rompa cada 60 días ni caduque cuando un administrador cambie su contraseña personal de Facebook, usa un **Usuario del Sistema (System User)** dentro de **Meta Business Portfolio**.

### 3.1 Vinculación de Activos en Meta Business Portfolio

1. Ingresa a `business.facebook.com` con el Portfolio Comercial de `Club Spinning`.
2. En **Configuración del negocio > Cuentas > Páginas**, agrega o reclama tu Página oficial de Facebook.
3. En **Configuración del negocio > Cuentas > Cuentas de Instagram**, conecta `@clubspinning.online` (debe estar en modo **Cuenta Profesional — Empresa** y vinculada a la Página de Facebook).

### 3.2 Creación de Meta App y Usuario del Sistema (Admin System User)

1. En `developers.facebook.com`, crea una aplicación de tipo **Empresa (Business)** vinculada al mismo Business Portfolio y agrega los productos **Facebook Login for Business** e **Instagram Graph API** (usando la versión configurada `v25.0`).
2. Vuelve a **Meta Business Portfolio > Usuarios > Usuarios del sistema (System Users)** y pulsa **Agregar**:
   - Nombre: `clubspinning_automation_bot`
   - Rol: **Administrador (Admin)**
3. Con el Usuario del Sistema seleccionado, pulsa **Asignar activos**:
   - **Aplicaciones:** asigna tu Meta App con permiso **Control total / Administrar aplicación**.
   - **Páginas:** asigna la Página de Facebook de Club Spinning con control completo de contenido.
   - **Cuentas de Instagram:** asigna `@clubspinning.online` con permisos de publicación y lectura.
4. Pulsa **Generar nuevo token**, selecciona tu App, elige expiración **Nunca** (non-expiring System User Token) y marca exactamente estos permisos:
   - `pages_show_list`
   - `pages_read_engagement`
   - `pages_manage_posts`
   - `instagram_basic`
   - `instagram_content_publish`
   - `publish_video`
   - `business_management` (recomendado cuando se consultan activos asignados del portafolio)

### 3.3 Descubrimiento de `META_PAGE_ID` y `META_IG_USER_ID` con `curl.exe`

> **Caveat técnico importante:** Al consultar `/v25.0/me/accounts` con un token de **System User**, Meta suele devolver `{"data":[]}` vacío porque los Usuarios del Sistema no tienen un perfil personal de usuario, sino **activos asignados en el portafolio**. Usa los endpoints `me/assigned_pages` y `me/assigned_instagram_accounts`.

Ejecuta desde Windows (`curl.exe`), sustituyendo `TU_META_ACCESS_TOKEN` por tu token de pruebas en terminal (y nunca guardando el token real en código o archivos versionados):

```cmd
curl.exe -s "https://graph.facebook.com/v25.0/me/assigned_pages?fields=id,name,access_token,instagram_business_account&access_token=TU_META_ACCESS_TOKEN"
```

```cmd
curl.exe -s "https://graph.facebook.com/v25.0/me/assigned_instagram_accounts?fields=id,username&access_token=TU_META_ACCESS_TOKEN"
```

Si ya conoces el `PAGE_ID` de Facebook y quieres confirmar directamente el ID de Instagram vinculado y su Page Access Token:

```cmd
curl.exe -s "https://graph.facebook.com/v25.0/PAGE_ID?fields=instagram_business_account,access_token&access_token=TU_META_ACCESS_TOKEN"
```

Anota:
- El campo `id` de la Página → será `META_PAGE_ID` en `.env`.
- El campo `instagram_business_account.id` (o `id` de `assigned_instagram_accounts`) → será `META_IG_USER_ID` en `.env`.

### 3.4 Recordatorio de Límites Operativos en Graph API `v25.0`

- **Instagram (`/{ig-user-id}/media` → `/{ig-user-id}/media_publish`):**
  - Proceso obligatorio en 2 pasos (crear contenedor → consultar `status_code=FINISHED` → publicar).
  - **NO tiene programación nativa** (contenedores no publicados expiran a las 24 h); el motor R3 dispara en la ventana del día.
  - Imágenes/slides: **JPEG `<= 8 MB`** (relación `4:5` a `1.91:1`) en URL HTTPS pública; **máximo 10 slides** en carrusel; caption `<= 2,200` caracteres, `<= 30` hashtags, `<= 20` menciones; **nunca enviar `alt_text` en Reels o Stories**. Tope de plataforma: 100 publicaciones y 400 contenedores por cada 24 h.
- **Facebook Pages (`/{page-id}/feed|photos|videos`):**
  - Usa Page Access Token; admite programación nativa con `published=false` + `scheduled_publish_time` en segundos UNIX entre **10 minutos y 30 días** hacia el futuro.

---

## Fase 4: Configuración Local en Windows (`Python 3.13`), `.env` y CLI

### 4.1 Requisitos del Entorno Windows

- **Intérprete:** **Python 3.13** (por ejemplo `C:\Users\lenovo\AppData\Local\Programs\Python\Python313\python.exe`, o `python` si está en el `PATH`).
- **Cero dependencias externas en tiempo de ejecución:** el paquete `automation/` usa exclusivamente la biblioteca estándar de Python 3.13 (*stdlib-first*). Para correr las pruebas unitarias se usa `pytest`.
- **Rutas con espacios en OneDrive:** la carpeta del proyecto (`c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico`) contiene espacios; **envuelve siempre la ruta entre comillas dobles** en consola y tareas programadas.
- **Prohibición de scripts `.ps1`:** en sistemas Windows con `ExecutionPolicy` restringida, PowerShell bloquea archivos `.ps1` con `PSSecurityException`. Invoca siempre `python.exe` directamente.

### 4.2 Configuración de `.env` (Secretos Locales, Fuera de Git)

Copia `.env.example` hacia `.env` en la raíz del proyecto (`.gitignore` excluye `.env` automáticamente para evitar filtraciones) y completa los valores reales **únicamente** en ese archivo local `.env`:

```ini
# Modo de ejecución seguro por defecto (nunca activar live en pruebas locales)
AUTOMATION_MODE=dry_run
ALLOW_LIVE_PUBLISH=false

# Rutas de configuración (relativas a la raíz o absolutas entrecomilladas)
STUDIO_CONFIG_PATH=config/studio.example.json
CHANNELS_CONFIG_PATH=config/channels.example.json
CADENCE_CONFIG_PATH=config/cadence.json
STUDIO_TIMEZONE=America/Mexico_City

# WordPress REST API (clubspinning.online sobre HTTPS en Neubox)
WP_BASE_URL=https://clubspinning.online
WP_USERNAME=CHANGE_ME_wp_bot_username
WP_APP_PASSWORD=CHANGE_ME_wp_application_password
WP_DEFAULT_STATUS=draft

# Meta Graph API v25.0 (Facebook Page + Instagram Business Account)
META_GRAPH_API_VERSION=v25.0
META_PAGE_ID=CHANGE_ME_facebook_page_id
META_IG_USER_ID=CHANGE_ME_instagram_business_account_id
META_ACCESS_TOKEN=CHANGE_ME_meta_system_user_token

# Registro y diagnóstico
LOG_LEVEL=INFO
```

- **`ALLOW_LIVE_PUBLISH=false` por defecto:** funciona como compuerta de seguridad. Aunque alguien pase `--live` por error, el CLI rechazará cualquier envío externo mientras esta variable no valga exactamente `true`, existan todas las credenciales y `WP_BASE_URL` comience con `https://`.

### 4.3 Configuración de `config/studio.example.json`, `config/cadence.json` y `config/channels.example.json`

1. **`config/studio.example.json`:** Ajusta el perfil no secreto del estudio (`nombre`, `ciudad`, `colonia`, `direccion`, `horarios`, `url_reservas`, `whatsapp_e164`, `utm_defaults`, `hashtags_locales`, `palabras_clave_dm`).
2. **`config/cadence.json`:** Define la regla de cadencia (`wp_min_interval_days: 2`, `wp_max_interval_days: 3`, `wp_target_days_of_week`, franjas diarias IG/FB, día del reporte semanal y puntos de revisión humana).
3. **`config/channels.example.json`:** Define `wp_base_url` (`https://clubspinning.online`), `meta_graph_api_version` (`v25.0`), plantillas de endpoints y los **nombres de variables de entorno** (`WP_USERNAME`, `WP_APP_PASSWORD`, `META_PAGE_ID`, `META_IG_USER_ID`, `META_ACCESS_TOKEN`, `ALLOW_LIVE_PUBLISH`) — nunca valores reales de tokens.

### 4.4 Verificación y Ejecución Manual por CLI (`automation.cli`)

Abre **CMD** o **PowerShell**, sitúate en la carpeta del proyecto usando comillas y ejecuta en orden los cuatro comandos oficiales:

```cmd
cd /d "c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico"
```

1. **Validar sintaxis, esquemas JSON/TOML, higiene de plantillas y ausencia de secretos:**
   ```cmd
   python -m automation.cli validate --config-dir config --strict-secrets
   ```
   *(Debe terminar con código de salida `0`.)*

2. **Simular una ventana completa de 14 días sin tocar estado ni cuentas en vivo:**
   ```cmd
   python -m automation.cli simulate --start-date 2026-11-24 --days 14 --out-dir outbox\sim_14d
   ```
   *(Verifica que se generen entregables diarios de FB/IG y artículos WordPress cada 2–3 días dentro de `outbox\sim_14d`.)*

3. **Ejecutar el ciclo del día en modo seguro (`--dry-run` por defecto):**
   ```cmd
   python -m automation.cli run-cycle --date 2026-11-24 --channel all --dry-run --out-dir outbox --state-file state/cadence_state.json
   ```
   - Sintaxis general documentada del subcomando:
     `python -m automation.cli run-cycle [--date YYYY-MM-DD] [--channel all|wp|ig|fb] [--dry-run | --live] [--out-dir outbox] [--state-file state/cadence_state.json]`
   - Genera vistas previas Markdown/HTML/SVG, payloads HTTP simulados y bitácora redactada `audit.jsonl` (sin secretos) dentro de `outbox\`.
   - **Activación `--live` (solo tras validar todo en `--dry-run`):** cambia `ALLOW_LIVE_PUBLISH=true` en `.env` y ejecuta con `--live` en lugar de `--dry-run` (por seguridad, los artículos WP se crean por defecto en `status: "draft"` para revisión humana final antes de pasar a `publish`).

4. **Generar reporte semanal de KPIs y conversión presencial:**
   ```cmd
   python -m automation.cli weekly-report --metrics data/sample_metrics.json --date 2026-11-24 --out-dir outbox --dry-run
   ```

---

## Fase 5: Automatización Periódica en Windows (Task Scheduler — SIN `.ps1`)

> **Advertencia técnica crítica sobre `schtasks /create`:** Si ejecutas `schtasks /create /tn ... /tr "..."` directamente en consola sin importar un XML, Windows **no ofrece bandera para el directorio de trabajo** y arranca el proceso dentro de `C:\Windows\System32`. Como resultado, `python.exe -m automation.cli` fallará porque no encontrará el módulo `automation` ni `config/`. Utiliza **exclusivamente** la Opción A (GUI) o la Opción B (`schtasks /create /xml` con `<WorkingDirectory>`).

### Opción A — Programador de Tareas de Windows (`taskschd.msc`, interfaz gráfica)

1. Pulsa `Win + R`, escribe `taskschd.msc` y selecciona **Crear tarea...**.
2. **Pestaña General:** Nombre `ClubSpinning_Ciclo_Diario`, marca *"Ejecutar tanto si el usuario inició sesión como si no"* (o mientras tenga sesión activa).
3. **Pestaña Desencadenadores:** Nuevo → **Diariamente** a las `06:30:00` (15 minutos **antes** de la franja `stories_diarias` de las `06:45` definida en `config/cadence.json`).
4. **Pestaña Acciones:** Nueva → *Iniciar un programa*:
   - **Programa o script:** `C:\Users\lenovo\AppData\Local\Programs\Python\Python313\python.exe`
   - **Agregar argumentos:** `-m automation.cli run-cycle --dry-run --out-dir outbox --state-file state/cadence_state.json` *(cambia `--dry-run` por `--live` solo después de completar las pruebas con `--dry-run` y habilitar `ALLOW_LIVE_PUBLISH=true` en `.env`)*.
   - **Iniciar en (opcional) — OBLIGATORIO:** `c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico`
5. Crea una segunda tarea semanal (`ClubSpinning_Reporte_Semanal`) los **domingos a las 20:00** (en línea con `config/cadence.json` `weekly_kpi.run_hour_local: "20:00"`) con los argumentos:
   `-m automation.cli weekly-report --metrics data/sample_metrics.json --out-dir outbox --dry-run`
   y el mismo campo **Iniciar en** apuntando a `c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico`.

### Opción B — Registro por Línea de Comandos vía XML (`schtasks /create /xml`)

Guarda este XML temporalmente en tu carpeta personal (por ejemplo `C:\Users\lenovo\Desktop\clubspinning_daily_task.xml`, fuera del código fuente) **con codificación UTF-8** (predeterminada en VS Code y Notepad moderno; si exportas una tarea desde la GUI de `taskschd.msc` en UTF-16, asegúrate de que la declaración `encoding="..."` coincida exactamente con la codificación real del archivo) e impórtalo con `schtasks`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>2026-11-24T06:30:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay>
        <DaysInterval>1</DaysInterval>
      </ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>C:\Users\lenovo\AppData\Local\Programs\Python\Python313\python.exe</Command>
      <Arguments>-m automation.cli run-cycle --dry-run --out-dir outbox --state-file state/cadence_state.json</Arguments>
      <WorkingDirectory>c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
```

Comando de registro en Windows (con rutas entre comillas):

```cmd
schtasks /create /tn "ClubSpinning_Ciclo_Diario" /xml "C:\Users\lenovo\Desktop\clubspinning_daily_task.xml"
```

---

## Fase 6: Checklist Final de Arranque y Solución de Problemas Frecuentes

### 6.1 Checklist Rápido de Validación Pre-Producción

- [ ] Cuenta cPanel aislada creada en WHM para `clubspinning.online` y cuota de inodos verificada (`< 300,000`).
- [ ] AutoSSL activo y redirección HTTPS forzada; PHP `8.2`/`8.3` + `sodium` habilitados.
- [ ] `DISABLE_WP_CRON = true` en `wp-config.php` + Cron real cada 15–30 min con `>/dev/null 2>&1`.
- [ ] `.htaccess` incluye `SetEnvIf Authorization` y `RewriteRule .* - [E=HTTP_AUTHORIZATION:%{HTTP:Authorization}]`.
- [ ] `curl.exe -i -u ... /wp-json/wp/v2/users/me` devuelve `200 OK` y `POST /posts` devuelve `201 Created`.
- [ ] `curl.exe -A "facebookexternalhit/1.1" -I https://clubspinning.online` devuelve `200 OK` sin bloqueo Hotlink/WAF.
- [ ] System User Token en Meta Business Portfolio genera respuesta válida en `/v25.0/me/assigned_pages` y `/v25.0/me/assigned_instagram_accounts`.
- [ ] `python -m automation.cli validate --config-dir config --strict-secrets` y `simulate --days 14` finalizan con código `0`.
- [ ] Tarea programada en Windows usa `python.exe` directo (sin `.ps1`) con `<WorkingDirectory>` apuntando a `"c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico"`.

### 6.2 Tabla de Diagnóstico Rápido

| Síntoma / Error | Causa raíz habitual | Solución verificada |
|---|---|---|
| **`401 Unauthorized` (`rest_not_logged_in`) en WP REST API** | Falta `HTTP_AUTHORIZATION` en `.htaccess`, sitio sin HTTPS válido o extensión PHP `sodium` desactivada. | Verificar AutoSSL, agregar reglas `.htaccess` (sección 2.1) y activar `sodium` en MultiPHP. |
| **`403 Forbidden` en `POST /wp-json/wp/v2/posts`** | Regla OWASP de ModSecurity en Neubox bloqueando HTML/JSON del cuerpo. | Diagnóstico de 2 min en cPanel ModSecurity -> reactivar -> solicitar *whitelist* del Rule ID a soporte Neubox. |
| **Contenedor IG devuelve `status_code=ERROR`** | Imagen en formato `.webp`/`.png` (no JPEG), >8 MB, o Hotlink Protection bloqueando la descarga desde `wp-content/uploads/`. | Exportar como JPEG `< 8 MB` en `4:5`–`1.91:1`, desactivar Hotlink Protection en cPanel y probar con `facebookexternalhit/1.1`. |
| **`GET /v25.0/me/accounts` devuelve `{"data":[]}`** | Se está consultando un endpoint de perfil personal con un token de System User. | Usar `/v25.0/me/assigned_pages` y `/v25.0/me/assigned_instagram_accounts`, o consultar `/{page-id}?fields=instagram_business_account,access_token`. |
| **Artículos `future` quedan en *Missed schedule*** | `DISABLE_WP_CRON` activado sin Cron real en cPanel (o Cron fallando por ruta PHP incorrecta). | Verificar comando `/usr/bin/php /home/USUARIO_CPANEL/public_html/wp-cron.php >/dev/null 2>&1` cada 15 min en cPanel. |
| **Error PowerShell con `curl` o `.ps1`** | `curl` es alias de `Invoke-WebRequest`; `ExecutionPolicy` bloquea `.ps1`. | Usar siempre `curl.exe` en terminal y ejecutar `python.exe` directo en Task Scheduler. |
| **Task Scheduler falla con `No module named automation`** | Tarea creada con `schtasks /create` sin XML/GUI *Start in*, arrancando en `C:\Windows\System32`. | Configurar **Iniciar en (opcional)** en `taskschd.msc` o `<WorkingDirectory>` en XML hacia `"c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico"`. |
