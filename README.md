# Club Spinning Cumbres (`clubspinning.online`) — Marketing Orgánico, Cloudflare Pages (HTML Estático) y Automatización para Agente

Sistema integral de crecimiento orgánico local y automatización autónoma para **Club Spinning Cumbres** (`Plaza Kune, Local 208-A, frente a Patio Lincoln, Cumbres, Monterrey, N.L.`, estudio físico presencial de `12` bicicletas y clases de `40 min`), diseñado para operar sobre **Python `>= 3.13` (`stdlib-only`)** en Windows sin scripts `.ps1`, sin secretos embebidos y con modo seguro `--dry-run` por defecto.

> **Arquitectura Web Activa (Opción A — Cloudflare Pages vía GitHub):**
> Para máxima velocidad Core Web Vitals (`< 50–80 ms` con Brotli + HTTP/3) y SEO consolidado en `https://clubspinning.online/blog/` sin el peso de WordPress en hosting compartido, el proyecto incluye el generador estático **`automation/site_builder.py`**, la carpeta lista para publicar **`site/`** (landing real de Club Spinning Cumbres + blog estático + `sitemap.xml` + `robots.txt` + `_headers`) y despliegue automático vía GitHub (`python -m automation.cli build-site` y `publish-pages`). Ver guía completa en [`docs/05_guia_cloudflare_pages_github.md`](docs/05_guia_cloudflare_pages_github.md).

---

## 1. Resumen Ejecutivo (R1, R2 y R3)

| Pilar | Alcance y Estrategia | Documento / Código Principal |
|---|---|---|
| **R1 — Crecimiento Orgánico en Facebook e Instagram** | Plan hiperlocal (radio **3–5 km**) enfocado en llevar vecinos a clases presenciales: optimización de perfil IG/FB + Google Business Profile, geotags y SEO local, **IG Collabs** quincenales, Grupos y Eventos de Facebook, mecánica *"Invita a tu dupla"*, embudo DM por palabras clave (**`PRUEBA`**, **`HORARIOS`**, **`BICI`**) con recordatorios `T-24h` / `T-3h` y KPIs centrados en *Sends/Reach*, *Saves/Reach* y *Show-up %*. | [`docs/01_plan_crecimiento_fb_ig.md`](docs/01_plan_crecimiento_fb_ig.md) |
| **R2 — Evaluación Objetiva y Estrategia WordPress (`clubspinning.online`)** | Evaluación ponderada con veredicto **SÍ CONDICIONAL** (**`8.65 / 10`** frente a Landing Estática `6.65 / 10` y Solo Redes `6.10 / 10`) aprovechando un plan **Hosting Reseller WHM/cPanel en Neubox** existente (`$0 MXN` incremental de hosting). Cadencia editorial cada **2–3 días** (Lun/Mié/Vie `07:30 h`) en 4 clústeres SEO (`cat. ID 2..5`), regla dual de infografías (SVG/WebP web + JPEG `<= 8 MB` para Meta), videos solo por embed externo (cero `.mp4` locales), flywheel Blog ↔ Redes y guía completa de despliegue en Neubox. | [`docs/02_evaluacion_estrategia_wordpress_neubox.md`](docs/02_evaluacion_estrategia_wordpress_neubox.md) y [`docs/04_guia_configuracion_despliegue.md`](docs/04_guia_configuracion_despliegue.md) |
| **R3 — Motor de Automatización y Plantillas para Agente** | Paquete Python `>= 3.13` sin dependencias externas en ejecución (`dependencies = []`), configuración externalizada (`.env.example` + `config/*.json`), `15` plantillas completas en español, banco semilla de `12` temas en `4` clústeres, motor de cadencia idempotente (`YYYY-MM-DD:<channel>:<slot>` con escritura atómica `os.replace`), validación estricta de límites WP/IG/FB, modo `--dry-run`/`simulate` determinista y adaptadores `--live` protegidos por 4 compuertas + `status="draft"` en WP vía CLI. | [`docs/03_estrategia_automatizaciones_agente.md`](docs/03_estrategia_automatizaciones_agente.md) y `automation/` |

---

## 2. Mapa Completo de Directorios y Archivos Reales

Estructura real verificada del repositorio (**48 archivos versionados**):

```text
Mkt Organico/
├── .env.example                                  # Plantilla segura de variables de entorno (valores CHANGE_ME_*)
├── .gitignore                                    # Excluye .env, *.local.json, outbox/, state/, logs/, cachés
├── pyproject.toml                                # Metadatos del paquete, Python >=3.13, dependencies = [] y pytest
├── README.md                                     # Documentación raíz, quickstart, comandos y checklist --live
├── automation/                                   # Motor modular Python 3.13 stdlib-only (8 archivos)
│   ├── __init__.py                               # Versión del paquete y excepción base AutomationError
│   ├── cadence_engine.py                         # Cadencia 2–3d WP, diaria IG/FB, KPI dominical, idempotencia y os.replace
│   ├── cli.py                                    # Subcomandos validate, run-cycle, simulate, weekly-report + UTF-8 stdio
│   ├── config_loader.py                          # Carga studio/cadence/channels, .env (BOM/comillas) y escaneo de secretos
│   ├── content_generator.py                      # Sustitución {{tokens}}, Markdown->HTML, SVG y límites WP/IG/FB API
│   ├── kpi_reporter.py                           # Cálculo scorecard semanal y conversión física (MD + JSON)
│   ├── publishers.py                             # DryRunPublisher, LivePublisher (4 compuertas + reintentos) y redacción
│   └── validators.py                             # Validación AST stdlib-only, esquemas, 15 plantillas×12 temas y secretos
├── config/                                       # Configuración externalizada no secreta (3 archivos)
│   ├── cadence.json                              # Horarios America/Mexico_City, intervalos WP 2–3d, límites y checkpoints
│   ├── channels.example.json                     # Endpoints WP/Meta v25.0, category_ids (2..5) y nombres de env vars
│   └── studio.example.json                       # Perfil de estudio presencial, horarios, UTMs, hashtags y keywords DM
├── data/                                         # Datos semilla de contenido y métricas (2 archivos)
│   ├── sample_metrics.json                       # Métricas semanales ejemplo (IG, FB, WP y asistencia física en estudio)
│   └── topic_backlog.json                        # 12 temas completos en 4 clústeres (spin-001..spin-012)
├── docs/                                         # Documentación estratégica y técnica (4 archivos)
│   ├── 01_plan_crecimiento_fb_ig.md              # Plan maestro orgánico FB, IG, GBP y embudo DM (R1)
│   ├── 02_evaluacion_estrategia_wordpress_neubox.md # Evaluación WP en Neubox Reseller y estrategia 2–3d (R2)
│   ├── 03_estrategia_automatizaciones_agente.md  # Estrategia agente, tabla 1:1 (14 flujos), bucle y guardrails (R3)
│   └── 04_guia_configuracion_despliegue.md       # Despliegue WHM/cPanel Neubox, Meta System User y Windows Task Scheduler
├── templates/                                    # 15 plantillas en español validadas por validators.py
│   ├── facebook/                                 # Plantillas Facebook Page y comunidad (3 archivos)
│   │   ├── evento_rodada.md                      # Convocatoria a rodada presencial / Open House (Jue/Sáb)
│   │   ├── post_articulo_blog.md                 # Difusión de artículo clubspinning.online con UTM (Lun/Mié/Vie)
│   │   └── post_comunidad_local.md               # Publicación conversacional para Página y grupos vecinales (Mar/Dom)
│   ├── instagram/                                # Plantillas Instagram (4 archivos)
│   │   ├── caption_local.md                      # Post imagen única hiperlocal con alt_text (Mié/Dom)
│   │   ├── carousel_slides.md                    # Carrusel educativo 7 slides <= 10 límite API (Lun/Vie)
│   │   ├── reel_script.md                        # Guion de Reel 4 escenas + caption para grabación en estudio (Mar/Jue/Sáb)
│   │   └── stories_diarias.md                    # Secuencia diaria de 4 frames + verificación de cupos (Lun–Dom 06:45)
│   ├── prompts/                                  # Prompts operativos para agente LLM (4 archivos)
│   │   ├── prompt_articulo_wp.md                 # Redacción/enriquecimiento de borradores WP cada 2–3 días
│   │   ├── prompt_atomizador_social.md           # Derivación 1-a-N de artículo WP hacia IG/FB
│   │   ├── prompt_diario_agente.md               # Orquestación diaria consciente de cupos y límites Meta/WP
│   │   └── prompt_reporte_semanal.md             # Análisis dominical de KPIs y retroalimentación Social -> Blog
│   └── wordpress/                                # Plantillas WordPress y activo SVG (4 archivos)
│       ├── articulo_educativo.md                 # Guía educativa SEO (3 secciones, 3 FAQs y CTA presencial)
│       ├── infografia_base.svg                   # Infografía vectorial 1080×1350 generada como <slug>_infografia.svg
│       ├── post_infografia.md                    # Artículo con regla dual SVG/WebP web + JPEG social
│       └── post_video.md                         # Artículo con embed externo (youtube-nocookie/Reel) sin MP4 local
├── tests/                                        # Suite unitaria y de integración (5 archivos, pytest)
│   ├── test_cadence_and_idempotency.py           # Cadencia 2–3d, idempotencia, rotación sin repetición y guardado atómico
│   ├── test_config_and_secrets.py                # Carga config, BOM .env, validación HTTPS/v25.0, escáner y redacción
│   ├── test_dry_run_cli.py                       # Subcomandos CLI, compuertas --live, cp1252 UTF-8 y mocks LivePublisher
│   ├── test_templates_and_rendering.py           # 15 plantillas × 12 temas, XML SVG y restricciones WP/IG/FB API
│   └── test_tier5_adversarial.py                 # Endurecimiento adversarial Tier 5 (caja blanca y cobertura límite)
└── tests_e2e/                                    # Suite E2E opaque-box Tiers 1–5 (7 archivos)
    ├── __init__.py
    ├── conftest.py
    ├── test_tier1_features.py
    ├── test_tier2_boundaries.py
    ├── test_tier3_cross_feature.py
    ├── test_tier4_scenarios.py
    └── test_tier5_adversarial.py
```

**Artefactos en tiempo de ejecución (excluidos por `.gitignore`, nunca se versionan):**
- `.env`: credenciales reales locales (`WP_USERNAME`, `WP_APP_PASSWORD`, `META_PAGE_ID`, `META_IG_USER_ID`, `META_ACCESS_TOKEN`, `ALLOW_LIVE_PUBLISH`).
- `config/studio.local.json`, `config/studio.json`, `config/channels.local.json`, `config/channels.json`: personalizaciones locales del estudio real que anulan automáticamente a los `.example.json` dentro de `--config-dir`.
- `outbox/` (o `out/`): entregables renderizados por fecha (`<YYYY-MM-DD>/*.md`, `*.html`, `*_infografia.svg`, `payloads/*.json`, `weekly_kpi_*.md/.json`), resúmenes de simulación y bitácora redactada `audit.jsonl`.
- `state/`: estado persistente idempotente (`state/cadence_state.json`).

---

## 3. Guía Rápida de Puesta en Marcha en Windows (Python 3.13, Sin `.ps1`)

### 3.1 Requisitos y Reglas de Terminal en Windows

- **Python `>= 3.13`:** El runtime de `automation/` utiliza exclusivamente la biblioteca estándar de Python (`dependencies = []` en `pyproject.toml`). Solo las pruebas automatizadas requieren `pytest`.
- **Sin archivos `.ps1`:** Para evitar bloqueos por `ExecutionPolicy` (`PSSecurityException`), toda ejecución manual y programada invoca directamente `python` / `python.exe -m automation.cli`.
- **Rutas con espacios en OneDrive:** La ruta del proyecto contiene espacios; envuélvela siempre entre comillas dobles:
  - En **CMD (`cmd.exe`)**:
    ```cmd
    cd /d "c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico"
    ```
  - En **Windows PowerShell**:
    ```powershell
    Set-Location -LiteralPath "c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico"
    ```
- **Consola UTF-8 automática:** `automation/cli.py` reconfigura `stdout`/`stderr` a UTF-8 al arrancar, evitando fallos por acentos o emojis en consolas `cp1252`.

### 3.2 Configuración Externalizada Inicial

1. **Crear `.env` local (solo para pruebas con credenciales o paso a `--live`; en `--dry-run` no es obligatorio editar secretos):**
   ```cmd
   copy .env.example .env
   ```
   Completa en `.env` los valores reales cuando vayas a usar `--live` (`WP_BASE_URL`, `WP_USERNAME`, `WP_APP_PASSWORD`, `META_PAGE_ID`, `META_IG_USER_ID`, `META_ACCESS_TOKEN`, manteniendo `ALLOW_LIVE_PUBLISH=false` hasta terminar la validación).
2. **Personalizar datos reales del estudio sin ensuciar los archivos ejemplo:**
   - Copia `config/studio.example.json` a `config/studio.local.json` (ignorado por Git) y reemplaza los datos de ejemplo (especialmente `whatsapp_e164` `+525500000000`, `whatsapp_url_base`, `direccion`, `horarios` y `aliados_locales`).
   - Si deseas ajustar canales o IDs de categorías WordPress (`2..5`), crea `config/channels.local.json` a partir de `config/channels.example.json`.
   - Revisa `config/cadence.json` para confirmar zona horaria (`America/Mexico_City`), cadencia WP cada `2–3` días (`monday`, `wednesday`, `friday` a las `07:30 h`), franjas IG (`06:45 h` y `12:30 h`), FB (`13:00 h`) y reporte dominical (`20:00 h`).
   - *(Nota técnica: `load_config` resuelve `*.local.json -> *.json -> *.example.json` dentro de `--config-dir`; las llaves `STUDIO_CONFIG_PATH`, `CHANNELS_CONFIG_PATH`, `CADENCE_CONFIG_PATH`, `STUDIO_TIMEZONE`, `AUTOMATION_MODE` y `LOG_LEVEL` de `.env.example` son metadatos informativos.)*

---

## 4. Comandos Verificados de Operación y Pruebas

Todos los comandos siguientes se ejecutan desde `"c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico"` (si solo estás verificando sin querer conservar artefactos en la raíz, apunta `--out-dir` y `--state-file` a una carpeta temporal bajo `%TEMP%` o `$env:TEMP` y bórrala al terminar; `outbox\` y `state\` ya están ignorados por Git):

1. **Verificación de sintaxis Python en todo el proyecto:**
   ```cmd
   python -m compileall -q automation tests tests_e2e
   ```
2. **Validación integral offline (AST `stdlib-only`, `pyproject.toml`, `config/*.json`, `12` temas, `15` plantillas y escaneo estricto de secretos):**
   ```cmd
   python -m automation.cli validate --strict-secrets
   ```
3. **Simulación aislada de 7 días (o 14 días) sin tocar estado productivo ni hacer llamadas de red:**
   ```cmd
   python -m automation.cli simulate --start-date 2026-11-24 --days 7 --out-dir outbox\simulation
   ```
4. **Ejecución del ciclo diario en modo seguro `--dry-run` (por defecto):**
   ```cmd
   python -m automation.cli run-cycle --date 2026-11-24 --channel all --dry-run --out-dir outbox --state-file state/cadence_state.json
   ```
   *(Agrega `--include-kpi` los domingos para incluir el reporte semanal dentro del ciclo; reemplaza `--dry-run` por `--live` únicamente tras completar el checklist de la sección 6. Incluso con `--live`, el CLI crea entradas de WordPress en `status="draft"` para revisión humana.)*
5. **Generación del reporte semanal de KPIs y conversión al estudio físico:**
   ```cmd
   python -m automation.cli weekly-report --metrics data/sample_metrics.json --date 2026-11-24 --out-dir outbox --dry-run
   ```
6. **Ejecución de pruebas automatizadas (`pytest`):**
   ```cmd
   python -m pytest -q
   ```
   *(Ejecuta las `115` pruebas de `tests/` configuradas en `pyproject.toml`; para ejecutar también la suite E2E independiente, corre `python -m pytest tests_e2e -q`.)*

**Automatización periódica en Windows:** Para programar la ejecución diaria (`06:30 h`) y dominical (`20:00 h`) mediante `taskschd.msc` o `schtasks /create /xml` definiendo obligatoriamente `<WorkingDirectory>` hacia `"c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico"` (sin `.ps1`), sigue paso a paso la **Fase 5** de [`docs/04_guia_configuracion_despliegue.md`](docs/04_guia_configuracion_despliegue.md).

---

## 5. Índice Enlazado a la Documentación

| Documento | Audiencia y Propósito | Requerimientos Cubiertos |
|---|---|---|
| [`docs/01_plan_crecimiento_fb_ig.md`](docs/01_plan_crecimiento_fb_ig.md) | Dirección de estudio, community manager y recepción: posicionamiento hiperlocal (3–5 km), GBP, IG Collabs, Grupos/Eventos FB, 5 pilares, cadencia semanal, guiones listos y embudo DM -> bici presencial. | **R1** / **F1** |
| [`docs/02_evaluacion_estrategia_wordpress_neubox.md`](docs/02_evaluacion_estrategia_wordpress_neubox.md) | Dirección y estrategia digital: matriz comparativa ponderada (`8.65/10`, **SÍ Condicional**), límites reales de Neubox Reseller, disparadores de reversión, 4 clústeres SEO, regla dual de infografías, cero MP4 locales y flywheel Blog ↔ Redes. | **R2** / **F2, F3** |
| [`docs/03_estrategia_automatizaciones_agente.md`](docs/03_estrategia_automatizaciones_agente.md) | Operador técnico y agente autónomo: arquitectura end-to-end, estrategias accionables, **tabla maestra 1:1** de 14 filas (frecuencia, entradas, salidas, checkpoints y comando exacto), bucle idempotente, reintentos y guardrails. | **R3** / **F9** |
| [`docs/04_guia_configuracion_despliegue.md`](docs/04_guia_configuracion_despliegue.md) | Implementador en producción: WHM/cPanel aislado en Neubox, AutoSSL, PHP `8.2/8.3` + `sodium`, `.htaccess` `HTTP_AUTHORIZATION`, ModSecurity, Hotlink/`facebookexternalhit`, Cron real, Meta System User (`v25.0`), `.env` y Task Scheduler Windows. | **R2, AC3** / **F4** |

---

## 6. Checklist de Paso a Producción (`--live`)

No actives `--live` ni `ALLOW_LIVE_PUBLISH=true` hasta confirmar cada punto siguiente:

- [ ] **Neubox WHM/cPanel aislado:** Cuenta cPanel exclusiva para `clubspinning.online`, cuota de inodos verificada (`< 300,000`), cero respaldos locales en cPanel (UpdraftPlus hacia Drive/S3) y cero videos `.mp4`/`.mov` en `wp-content/uploads/`.
- [ ] **HTTPS, PHP y Cron real en WordPress:** **AutoSSL** activo + *Force HTTPS Redirect*, PHP `8.2`/`8.3` con **`sodium`** habilitado, permalinks `/%postname%/`, `DISABLE_WP_CRON = true` en `wp-config.php` y Cron real en cPanel cada 15–30 min con `>/dev/null 2>&1`.
- [ ] **WP REST API y Correo verificado:** `.htaccess` con `SetEnvIf Authorization` y `RewriteRule .* - [E=HTTP_AUTHORIZATION:%{HTTP:Authorization}]`; `curl.exe -i -u ... /wp-json/wp/v2/users/me` devuelve `200 OK`; prueba `POST /wp-json/wp/v2/posts` devuelve `201 Created` sin bloqueo `403` de ModSecurity; **WP Mail SMTP** conectado a proveedor externo (Brevo/SES).
- [ ] **Acceso abierto para Meta (`facebookexternalhit`):** Hotlink Protection desactivado (o con excepción para `facebook.com`, `instagram.com`, `clubspinning.online`) y `curl.exe -A "facebookexternalhit/1.1" -I https://clubspinning.online` responde `200 OK`.
- [ ] **Meta Business Portfolio (`v25.0`):** Cuenta IG Profesional vinculada a Página FB, **System User Admin** con token sin expiración (`pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `instagram_basic`, `instagram_content_publish`, `publish_video`, `business_management`) e IDs verificados vía `/v25.0/me/assigned_pages` y `/v25.0/me/assigned_instagram_accounts`.
- [ ] **Identidad real del estudio:** `config/studio.local.json` actualizado con WhatsApp comercial real (reemplazando `+525500000000`), dirección, horarios y ligas reales, más medios JPEG `<= 8 MB` (`4:5` / `1200×630`) alojados en HTTPS para piezas IG/FB.
- [ ] **Validación y simulacro locales en verde:** `validate --strict-secrets`, `simulate --days 7`, `run-cycle --dry-run` y `python -m pytest -q` ejecutados con código de salida `0`.
- [ ] **Activación controlada:** Cambiar `ALLOW_LIVE_PUBLISH=true` en `.env` manteniendo **`WP_DEFAULT_STATUS=draft`** (además de la protección integrada del CLI que fuerza `draft` en WordPress) y revisar manualmente cada borrador (`cp_wp_draft_review`) en WP Admin antes de pasarlo a `publish`.
