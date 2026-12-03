# Estrategia de Automatizaciones y Operación de Agente Autónomo — Club Spinning (`clubspinning.online`)

> **Propósito del documento:** Definir las estrategias accionables de automatización (Requerimiento R3), establecer la **correspondencia exacta 1:1** entre la estrategia orgánica/editorial (`docs/01` y `docs/02`) y el motor implementado en Python 3.13 (`automation/`, `config/`, `data/`, `templates/`), detallar el bucle operativo idempotente y fijar los controles de fallos, reintentos y seguridad para operación continua en Windows y hosting reseller Neubox.
>
> **Documentos vinculados del proyecto:**
> - Plan orgánico en Facebook e Instagram (R1): [`docs/01_plan_crecimiento_fb_ig.md`](01_plan_crecimiento_fb_ig.md)
> - Evaluación objetiva y estrategia editorial WordPress en `clubspinning.online` (R2): [`docs/02_evaluacion_estrategia_wordpress_neubox.md`](02_evaluacion_estrategia_wordpress_neubox.md)
> - Guía de configuración y despliegue técnico en Neubox, Meta API `v25.0` y Windows Task Scheduler (AC3): [`docs/04_guia_configuracion_despliegue.md`](04_guia_configuracion_despliegue.md)

---

## 1. Resumen Ejecutivo y Arquitectura del Agente Autónomo

El ecosistema de crecimiento orgánico de **Club Spinning Studio** (`Av. División del Norte 1420, Col. Del Valle, CDMX`, capacidad real de `24` bicicletas) combina generación determinista de entregables, validación estricta previa al envío y compuertas de publicación segura. En lugar de scripts frágiles o dependencias externas pesadas, el proyecto opera un motor modular en **Python `>= 3.13` con cero dependencias de terceros en tiempo de ejecución** (`dependencies = []` en `pyproject.toml`, verificado por `automation/validators.py`).

### 1.1 Flujo Arquitectónico de Extremo a Extremo

```text
[Windows Task Scheduler (sin .ps1)] — 06:30 diario / Dom 20:00 semanal
   │  WorkingDirectory: "c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico"
   ▼
[python -m automation.cli] (_reconfigure_stdio_utf8() -> UTF-8 seguro en consola Windows)
   │
   ├──► 1. automation/config_loader.py
   │       • Carga studio (.local -> studio -> studio.example), cadence.json y channels (.local -> channels -> channels.example)
   │       • Lee .env (UTF-8 BOM/comillas) y escanea secretos literales en JSON
   │
   ├──► 2. automation/cadence_engine.py
   │       • Evalúa tareas debidas: WP (cada 2–3 días), IG (06:45 Stories + 12:30 Feed), FB (13:00 Page) y KPI (Dom 20:00)
   │       • Aplica clave idempotente YYYY-MM-DD:<channel>:<slot> y rotación sin repetir clúster/tema consecutivo
   │
   ├──► 3. automation/content_generator.py
   │       • Cruza tarea + tema de data/topic_backlog.json + config -> sustituye tokens {{...}}
   │       • Renderiza Markdown, HTML básico (WP), infografía SVG (WP) y payloads API
   │       • Valida límites de plataforma (validate_platform_constraints)
   │
   ├──► 4. automation/validators.py
   │       • Pre-vuelo offline (validate --strict-secrets): AST stdlib-only, TOML/JSON, backlog, 15 plantillas × 12 temas, secretos
   │
   └──► 5. automation/publishers.py + automation/kpi_reporter.py
           ├── Modo por defecto (--dry-run): DryRunPublisher -> sin red, payloads simulados + previews + audit.jsonl
           ├── Modo protegido (--live): LivePublisher -> 4 compuertas (verify_live_guard) + WP siempre en status="draft" vía CLI
           ├── Reporte semanal (weekly-report / --include-kpi): weekly_kpi_<fecha>.md/.json
           └── Persistencia atómica (atomic_write_text con os.replace): outbox/ + state/cadence_state.json + audit.jsonl
```

### 1.2 Runtime Python 3.13, Consola Windows y Resolución de Configuración

1. **Estándar `stdlib-only` (`pyproject.toml`):**
   - `requires-python = ">=3.13"` y `dependencies = []`.
   - `automation/validators.py` (`check_python_syntax_and_stdlib`) inspecciona el AST de todo `automation/*.py` y bloquea cualquier importación de terceros como `pyyaml`, `jsonschema`, `requests`, `python_dotenv`, `ruff` o `flake8`. `pytest` se utiliza exclusivamente para la suite de pruebas (`tests/` y `tests_e2e/`).
   - **Prohibición de scripts `.ps1`:** Ningún flujo requiere archivos PowerShell `.ps1` (evitando bloqueos `PSSecurityException` por `ExecutionPolicy`); el Programador de Tareas invoca directamente `python.exe -m automation.cli ...`.
2. **Manejo UTF-8 en consola Windows (`automation/cli.py`):**
   - Al iniciar `main()`, `_reconfigure_stdio_utf8()` reconfigura `sys.stdout` y `sys.stderr` con `encoding="utf-8", errors="replace"`, evitando errores `UnicodeEncodeError` en terminales Windows `cp1252` cuando los textos incluyen acentos en español o emojis sin requerir `PYTHONUTF8=1`.
3. **Resolución de `--config-dir` vs. `.env` (`automation/config_loader.py`):**
   - `load_config(config_dir, dotenv_path)` **resuelve los archivos JSON directamente dentro de `--config-dir`** (por defecto `config/`) siguiendo esta precedencia explícita:
     - Perfil del estudio: `studio.local.json` -> `studio.json` -> `studio.example.json`
     - Reglas de cadencia: `cadence.json`
     - Definición de canales: `channels.local.json` -> `channels.json` -> `channels.example.json`
   - Los archivos `*.local.json`, `studio.json`, `channels.json` y `.env` están excluidos en `.gitignore`.
   - **Variables `.env` activas vs. llaves informativas en `.env.example`:**
     - **9 variables consumidas activamente por `ChannelsConfig` / `LivePublisher` (`config_loader.py`):** `ALLOW_LIVE_PUBLISH`, `WP_BASE_URL`, `WP_USERNAME`, `WP_APP_PASSWORD`, `WP_DEFAULT_STATUS`, `META_GRAPH_API_VERSION`, `META_ACCESS_TOKEN`, `META_IG_USER_ID`, `META_PAGE_ID`.
     - **6 llaves informativas/metadatos en `.env.example` (no consumidas por `config_loader.py` ni `cli.py`):** `AUTOMATION_MODE`, `STUDIO_CONFIG_PATH`, `CHANNELS_CONFIG_PATH`, `CADENCE_CONFIG_PATH`, `STUDIO_TIMEZONE`, `LOG_LEVEL`. Para usar archivos de configuración alternos en CLI se pasa `--config-dir <ruta>`, y la zona horaria operativa se lee de `config/cadence.json` (`"America/Mexico_City"`).
     - **Matiz exacto de versión Graph API y URL de WordPress:** `LivePublisher` y `_build_requests_spec` leen la versión de Graph API desde `channels.meta.graph_api_version` (`"v25.0"`, validada como `>= v22.0` en `config_loader.py`), mientras que para WordPress `LivePublisher` evalúa `env.get("WP_BASE_URL") or channels.wordpress.base_url` (`https://clubspinning.online`).

---

## 2. Propuestas y Estrategias Accionables para Agente Autónomo

Cada etapa del plan de marketing presencial (`docs/01` y `docs/02`) se traduce en una estrategia operativa concreta ejecutada entre el agente (`automation.cli`) y los puntos de control del estudio físico (`human_checkpoints` de `config/cadence.json`).

### 2.1 Estrategia Pre-vuelo: Validación Integral sin Red

- **Objetivo:** Garantizar que ningún cambio de configuración, nueva plantilla o actualización del banco de temas introduzca errores de sintaxis, tokens `{{...}}` sin sustituir, SVGs malformados o secretos expuestos antes de correr un ciclo.
- **Acción automatizada:** Ejecutar `python -m automation.cli validate --config-dir config --strict-secrets` antes de cualquier cambio de configuración o paso a `--live`.
- **Verificaciones ejecutadas (`automation/validators.py`):**
  1. `python_syntax_and_stdlib`: compilación AST de todos los `.py` en `automation/` y `tests/`, exigiendo cumplimiento estricto `stdlib-only` en `automation/` (mientras `tests/` utiliza `pytest`).
  2. `toml_and_configs`: validación de `pyproject.toml` (`dependencies = []`) y esquemas de `studio`, `cadence` y `channels`.
  3. `data_files`: integridad de `data/topic_backlog.json` (`>= 10` temas, `4` clústeres, `2..10` slides por carrusel) y `data/sample_metrics.json`.
  4. `templates_hygiene`: escaneo de las `15` plantillas (`.md`/`.svg`) descartando marcadores incompletos prohibidos (`STUB_RE`), renderizado completo contra los `12` temas sin fuga de llaves `{{...}}` y parseo XML estricto de `infografia_base.svg`.
  5. `secret_scanner`: escaneo recursivo del workspace (incluyendo `.env` cuando se pasa `--strict-secrets`) verificando `0` secretos reales embebidos.

### 2.2 Estrategia Diaria: Instagram + Facebook + Embudo DM + Comunidad Local

Opera todos los días (`monday` a `sunday`) en `America/Mexico_City` con tres salidas preparadas por el agente antes de la apertura de clases (`06:30 h`) y operación híbrida con recepción:

1. **Instagram Stories Diarias (`06:45 h` — slot `stories_diarias`):**
   - Plantilla `templates/instagram/stories_diarias.md` (`3` a `5` frames; el backlog actual define `4` frames por tema).
   - Publicación vía `media_type: "STORIES"` con imagen JPEG HTTPS (`<= 8 MB`) y **sin** `caption` ni `alt_text` (regla estricta de Meta Graph API validada en `content_generator.py`).
   - **Checkpoint humano (`cp_stories_live_spots`):** Recepción confirma en el estudio los cupos libres reales de las **`24` bicicletas** del día antes de liberar las Stories y coloca manualmente los stickers interactivos (ubicación `Club Spinning`, encuesta de turno y enlace UTM a `/clase-prueba`), ya que la API no admite stickers interactivos.
2. **Instagram Feed Principal (`12:30 h` — slot `feed_principal`):**
   - Rotación semanal exacta definida en `config/cadence.json`:
     - **Lunes y Viernes:** `templates/instagram/carousel_slides.md` (`media_type: "CAROUSEL"`, `2` a `10` slides por API; el backlog semilla trae `7` slides por tema con URLs JPEG derivadas de `run_date` en `wp_public_media_base_url/YYYY/MM/<slug>-slide-01..07.jpg` y `alt_text <= 950` chars).
     - **Martes, Jueves y Sábado:** `templates/instagram/reel_script.md` (`media_type: "REELS"`, `video_url` HTTPS `.mp4`/`.mov`, `cover_url` JPEG HTTPS, `share_to_feed: true`, **sin `alt_text`**). **Checkpoint humano (`cp_reel_studio_footage`):** grabar clips reales con instructores y bicicletas del estudio en Col. Del Valle, sin marcas de agua de TikTok ni plantillas genéricas sin contexto local.
     - **Miércoles y Domingo:** `templates/instagram/caption_local.md` (`media_type: "IMAGE"`, `image_url` JPEG HTTPS, `alt_text` `<= 950` chars, copy hiperlocal con dirección `Av. División del Norte 1420` y zona `Del Valle, Narvarte y Nápoles`).
   - **Regla de Hashtags (sincronización `docs/01` ↔ `config/cadence.json`):** `docs/01` fija un piso editorial de **3 a 5 hashtags hiperlocales** para evitar señales de spam, mientras `config/cadence.json` parametriza `recommended_hashtags_min: 5` y `recommended_hashtags_max: 10` (siempre por debajo del tope duro de la API de **`30` hashtags** y `20` `@mentions`, y caption `<= 2,200` caracteres). `build_template_context` combina los `3` `hashtags_tema` del tema con `hashtags_locales` de `studio.example.json` para entregar una lista limpia dentro del rango `5–10` (y `<= 30`).
3. **Facebook Page + Grupos Vecinales (`13:00 h` — slot `publicacion_diaria`):**
   - Rotación semanal definida en `config/cadence.json`:
     - **Lunes, Miércoles y Viernes:** `templates/facebook/post_articulo_blog.md`. En estos días, `cadence_engine.py` prioriza `today_wp_topic_id` (el artículo WordPress del día o más reciente) siempre que no haya sido compartido consecutivamente, cerrando el puente Blog -> Facebook con tarjeta Open Graph y enlace `utm_fb_url`.
     - **Martes y Domingo:** `templates/facebook/post_comunidad_local.md` para fomentar debate local en la página y servir como base conversacional (sin spam de precios) en grupos vecinales de Del Valle/Narvarte/Nápoles.
     - **Jueves y Sábado:** `templates/facebook/evento_rodada.md` con `utm_fb_evento_url` (`utm_source=facebook_event`), límite explícito de `24` bicicletas y horario de rodada presencial.
   - Si se opta por programación nativa en Facebook Pages (`published: false` + `scheduled_publish_time`), `validate_platform_constraints` impone estrictamente entero UNIX en **segundos** (rechaza milisegundos `>= 10_000_000_000`) dentro de la ventana oficial de **`10` minutos a `30` días** en el futuro.
4. **Operación Híbrida del Embudo DM (`PRUEBA`, `HORARIOS`, `BICI`):**
   - Todas las plantillas IG/FB y WP exponen las tres palabras clave de `config/studio.example.json` (`PRUEBA`, `HORARIOS`, `BICI`) y los enlaces `utm_*` / `whatsapp_cta_url`.
   - **Checkpoint humano (`cp_dm_keyword_booking`):** Recepción atiende comentarios y DMs en ventana operativa `< 30 min` (meta óptima `< 5 min` de `docs/01`), califica en máximo 2 preguntas (experiencia + turno), cierra la bici reservada y dispara recordatorios manuales/WhatsApp **`T-24h`** y **`T-3h`** (llegar `15 min` antes para ajuste ergonómico) más seguimiento **`+2h`** post-clase.

### 2.3 Estrategia Cada 2–3 Días: WordPress (`clubspinning.online`) + Atomización 1-a-N

- **Cadencia determinista (`config/cadence.json` + `cadence_engine.py:is_wp_due`):**
  - `wp_min_interval_days: 2`, `wp_max_interval_days: 3`, `target_days_of_week: ["monday", "wednesday", "friday"]`, `publish_hour_local: "07:30"`.
  - Si `last_wp_post_date` es `None`, publica de inmediato; si han pasado `< 2` días, omite; si han pasado `>= 3` días, fuerza publicación; entre el día `2` y `3`, publica solo si el día coincide con lunes, miércoles o viernes.
- **Rotación de los 4 clústeres y categorías (`channels.example.json` + `data/topic_backlog.json`):**
  - `select_topic(..., prefer_different_cluster=state.last_wp_cluster)` evita repetir el mismo tema y el mismo clúster en artículos consecutivos.
  - Mapeo exacto a IDs de categoría WordPress en `channels.example.json`:
    - `principiantes_tecnica` -> categoría ID **`2`**
    - `salud_rendimiento` -> categoría ID **`3`**
    - `guia_local_comunidad` -> categoría ID **`4`**
    - `musica_mindset_retos` -> categoría ID **`5`**
  - El campo `tags` se envía como lista entera vacía `[]` (`content_generator.py`), validado como `list[int]`.
- **Los 3 formatos WP y reglas Neubox (`templates/wordpress/`):**
  1. `articulo_educativo.md` (temas `spin-002`, `004`, `007`, `011`): 3 secciones accionables, 3 FAQs y CTA presencial.
  2. `post_infografia.md` + `infografia_base.svg` (temas `spin-001`, `005`, `008`, `012`): implementa la **regla dual de activos** (`docs/02`): SVG vectorial (`<slug>_infografia.svg`, también generado en todo ciclo WP para inspección visual) o WebP `<= 80 KB` en web para cuidar la cuota de inodos de Neubox (`< 300,000`), acompañado de versión JPEG `<= 8 MB` en URL HTTPS para Meta Graph API.
  3. `post_video.md` (temas `spin-003`, `006`, `009`, `010`): embed externo (`youtube-nocookie.com` o IG Reel) con guion en 4 escenas y guía escrita, respetando la **prohibición absoluta de subir `.mp4`/`.mov` locales** a `wp-content/uploads/`.
- **Compuerta editorial `draft` obligatoria (`cp_wp_draft_review`):**
  - `config/cadence.json` y `channels.example.json` fijan `default_status: "draft"`.
  - Más importante aún: `PublishContext.allow_live_wp_publish` vale `False` por defecto y `automation/cli.py` no expone bandera para cambiarlo; por diseño, **toda ejecución de CLI `--live` fuerza `post_body["status"] = "draft"`** en `LivePublisher.publish()`. El equipo humano revisa el borrador HTML/MD, la infografía y el embed antes de promover manualmente a `publish` en WP Admin.
- **Atomización 1-a-N Blog -> Redes Sociales (`atomize_to_social: true`):**
  - Cada artículo publicado alimenta el mismo día o siguientes la distribución en Facebook (`post_articulo_blog.md` enlazando `today_wp_topic_id` / `linked_wp_topic_id`) y las piezas de Instagram (`carousel_slides.md`, `reel_script.md`, `caption_local.md`, `stories_diarias.md`) utilizando el dominio HTTPS de `clubspinning.online/wp-content/uploads/...` como origen de medios JPEG y Open Graph.

### 2.4 Estrategia Semanal (Domingos `20:00 h`): KPIs y Retroalimentación Inversa (Social -> Blog)

- **Ejecución automatizada:** Todos los domingos a las `20:00 h` (`weekly_kpi.day_of_week: "sunday"`, `run_hour_local: "20:00"`), el agente ejecuta `python -m automation.cli weekly-report --metrics data/sample_metrics.json --date YYYY-MM-DD --out-dir outbox --dry-run` (o mediante `run-cycle --include-kpi` en el ciclo dominical).
- **Scorecard evaluado por `automation/kpi_reporter.py`:**
  - `Sends/Reach` (IG): umbral de recomendación `< 2.5%` en `kpi_reporter.py` / `sample_metrics.json` (piso Mes 2–3 de `2.0%` en `docs/01`). En `data/sample_metrics.json`: **`3.46%`** (`168 / 4,850`).
  - `Saves/Reach` (IG): umbral `< 3.5%` (piso `2.5%` en `docs/01`). En `data/sample_metrics.json`: **`4.43%`** (`215 / 4,850`).
  - `DM Trial Inquiries` y `Booked First Rides`: alerta automática si `dm_inquiries < 10` o `booked < 5`. En `sample_metrics.json`: `52` consultas (`38` por keywords `PRUEBA:19`, `HORARIOS:11`, `BICI:8`) y `28` agendadas.
  - `Show-up %`: umbral mínimo **`>= 75.0%`**. En `sample_metrics.json`: **`82.14%`** (`23 / 28` asistencias, con `9` conversiones y `76.4%` ocupación).
  - `WP Artículos/semana`: mínimo **`2` artículos/semana** (`3` en `sample_metrics.json`).
  - `WP Orgánico -> WhatsApp/Reserva`: umbral mínimo **`>= 2.5%`** en `kpi_reporter.py` (meta `>= 3.5%–5.0%` en `docs/01`). En `sample_metrics.json`: **`13.66%`** (`56 / 410`).
- **Ciclo humano + retroalimentación inversa (`cp_weekly_kpi_and_tokens`):**
  1. Cruzar el reporte `weekly_kpi_<fecha>.md` con la bitácora física de recepción (asistencia real por keyword y UTM).
  2. Verificar vigencia de `META_ACCESS_TOKEN` (System User) y `WP_APP_PASSWORD`.
  3. Tomar las **3 objeciones o dudas más repetidas** de la semana en DMs/encuestas/grupos e inyectarlas como nuevos objetos de tema en `data/topic_backlog.json` (validando luego con `validate --strict-secrets`), cerrando el flywheel **Social -> Blog**.

### 2.5 Prompts Operativos del Agente LLM (`templates/prompts/`)

El directorio `templates/` contiene **15 plantillas** validadas al 100% por `automation/validators.py` sobre los `12` temas de `data/topic_backlog.json`, divididas en dos grupos funcionales claramente diferenciados:

1. **12 plantillas de ejecución directa por cadencia (`run-cycle` / `simulate` / `weekly_kpi`):**
   - `wordpress/` (4): `articulo_educativo.md`, `post_infografia.md`, `post_video.md`, `infografia_base.svg` (renderizada como activo complementario en cada tarea WP).
   - `instagram/` (4): `stories_diarias.md`, `carousel_slides.md`, `reel_script.md`, `caption_local.md`.
   - `facebook/` (3): `post_articulo_blog.md`, `post_comunidad_local.md`, `evento_rodada.md`.
   - `prompts/prompt_reporte_semanal.md` (1): asignado en `config/cadence.json` (`weekly_kpi.template`) y validado por `validators.py` combinando las `21` claves de `kpi_fields` con `2` claves base de `base_ctx` (`studio_nombre`, `studio_colonia` = `23` tokens únicos en la plantilla); durante la ejecución real, `kpi_reporter.py` genera programáticamente los archivos finales `weekly_kpi_<YYYY-MM-DD>.md` y `weekly_kpi_<YYYY-MM-DD>.json` para cálculo determinista sin alucinaciones numéricas, mientras `prompt_reporte_semanal.md` guía la interpretación ejecutiva de un agente LLM.
2. **3 prompts de razonamiento/enriquecimiento autónomo (`templates/prompts/`):**
   - `prompt_diario_agente.md`: orquestación cognitiva diaria del agente (verificación de cupos reales de 24 bicis, reglas de `cadence.json`, uso de Meta `v25.0` y WP HTTPS).
   - `prompt_articulo_wp.md`: redacción o ampliación de nuevos borradores WordPress cada 2–3 días manteniendo el `topic_slug`, `utm_wp_url`, `status=draft` y clúster asignado.
   - `prompt_atomizador_social.md`: descomposición 1-a-N de un artículo WP hacia Carousel (`carousel_total_slides` `<= 10`), Reel (`video_duracion_seg`) y Facebook (`utm_fb_url`, `utm_ig_url`, `hashtags_combinados`).
   - *Nota técnica exacta:* Estos 3 prompts se validan contra los `12` temas en `validate` (garantizando cero fugas de `{{tokens}}` y cero stubs), pero `run-cycle` y `simulate` no los emiten como entregables en `outbox/`; su función es instruir al agente LLM cuando redacta nuevos temas para `data/topic_backlog.json` o realiza revisión asistida antes de ejecutar `automation.cli`.

---

## 3. Tabla Maestra de Correspondencia 1:1 Estrategia ↔ Automatización

La siguiente tabla cubre de forma exhaustiva las **14 capacidades, flujos, plantillas y subcomandos** implementados en el repositorio, vinculando cada estrategia de `docs/01` y `docs/02` con su implementación exacta en `automation/`, `config/`, `data/` y `templates/`.

| ID / Estrategia | Frecuencia / Ventana (`America/Mexico_City`) | Entradas Requeridas | Salidas Generadas | Puntos de Control (Humanos y Técnicos) | Archivo / Módulo / Comando Exacto |
|---|---|---|---|---|---|
| **E01 — Pre-vuelo integral de entorno, plantillas y secretos** | Previo a despliegue, tras editar `config/`/`data/`/`templates/`, y previo a `--live` | `pyproject.toml`, `config/studio*.json`, `config/cadence.json`, `config/channels*.json`, `data/topic_backlog.json`, `data/sample_metrics.json`, `templates/**/*`, `.env` (con `--strict-secrets`) | Reporte por consola `[OK]`/`[FAIL]` de 5 checks (`python_syntax_and_stdlib`, `toml_and_configs`, `data_files`, `templates_hygiene`, `secret_scanner`); código de salida `0` o `1` | **Técnicos:** AST `stdlib-only` en `automation/`, `dependencies = []`, `>= 10` temas en `4` clústeres, `2..10` slides, `0` marcadores incompletos (`STUB_RE`), `0` tokens `{{...}}` filtrados, XML SVG válido, `0` secretos reales | `automation/validators.py` (`validate_workspace`), `automation/cli.py` (`_cmd_validate`) · `python -m automation.cli validate --config-dir config --strict-secrets` |
| **E02 — Blog WP: Artículo Educativo SEO Local** | Cada **2–3 días** (`wp_min_interval_days: 2`, `wp_max_interval_days: 3`), meta `Lun/Mié/Vie` `07:30 h` (cuando `wp_template_type == "articulo_educativo"`: `spin-002, 004, 007, 011`) | `config/cadence.json`, `config/studio*.json`, `config/channels*.json`, `data/topic_backlog.json`, `templates/wordpress/articulo_educativo.md`, `templates/wordpress/infografia_base.svg`, `state/cadence_state.json`, `.env` (`WP_*` si `--live`) | `outbox/<YYYY-MM-DD>/wp_articulo_principal_<slug>.md`, `<slug>.html`, `<slug>_infografia.svg`, `payloads/<YYYY-MM-DD>_wp_articulo_principal.json` (`wp_upload_media` simulado + `wp_create_post`), `outbox/audit.jsonl`, actualización `state/cadence_state.json`; en `--live`: `POST /wp-json/wp/v2/posts` (`status="draft"`) | **Humano:** `cp_wp_draft_review` (revisar borrador HTML/MD antes de cambiar `draft` -> `publish`). **Técnicos:** `is_wp_due()`, rotación sin repetir tema/clúster, `https://`, `categories` `[2..5]`, `tags=[]`, `validate_platform_constraints()`, CLI `--live` fuerza `status="draft"` (`allow_live_wp_publish=False`) | `automation/cadence_engine.py`, `automation/content_generator.py`, `automation/publishers.py`, `templates/wordpress/articulo_educativo.md` · `python -m automation.cli run-cycle --date YYYY-MM-DD --channel wp --dry-run` |
| **E03 — Blog WP: Post de Infografía Dual (Web SVG/WebP + Meta JPEG)** | Cada **2–3 días** (`Lun/Mié/Vie` `07:30 h`, cuando `wp_template_type == "post_infografia"`: `spin-001, 005, 008, 012`) | Mismas entradas base WP + `templates/wordpress/post_infografia.md` y `templates/wordpress/infografia_base.svg` (19 tokens escapados XML) | `outbox/<YYYY-MM-DD>/wp_articulo_principal_<slug>.md`, `<slug>.html`, `<slug>_infografia.svg` (1080×1350), `payloads/<YYYY-MM-DD>_wp_articulo_principal.json`, `outbox/audit.jsonl`; en `--live`: `POST /wp-json/wp/v2/posts` (`status="draft"`) | **Humano:** `cp_wp_draft_review` (validar SVG/WebP `<= 80 KB` para web y subir versión JPEG `<= 8 MB` en WP Media Library si se sindicará a IG/FB). **Técnicos:** `render_template_text(..., escape_html=True)` en SVG, parseo XML en `validators.py`, regla dual sin bloat de inodos en Neubox | `automation/content_generator.py`, `automation/publishers.py`, `templates/wordpress/post_infografia.md`, `templates/wordpress/infografia_base.svg` · `python -m automation.cli run-cycle --date YYYY-MM-DD --channel wp --dry-run` |
| **E04 — Blog WP: Post de Video con Embed Externo (Cero MP4 Local)** | Cada **2–3 días** (`Lun/Mié/Vie` `07:30 h`, cuando `wp_template_type == "post_video"`: `spin-003, 006, 009, 010`) | Mismas entradas base WP + `templates/wordpress/post_video.md`, `templates/wordpress/infografia_base.svg`, campo `video` del tema (`youtube_embed_url` / `reel_video_url_ejemplo`, 4 escenas) | `outbox/<YYYY-MM-DD>/wp_articulo_principal_<slug>.md`, `<slug>.html`, `<slug>_infografia.svg`, `payloads/<YYYY-MM-DD>_wp_articulo_principal.json`, `outbox/audit.jsonl`; en `--live`: `POST /wp-json/wp/v2/posts` (`status="draft"`) | **Humano:** `cp_wp_draft_review` (confirmar URL externa `youtube-nocookie.com`/IG Reel funcionando y **cero `.mp4`/`.mov` locales** en Neubox). **Técnicos:** `validate_platform_constraints()`, escape HTML seguro en `markdown_to_basic_html()`, `status="draft"` forzado en CLI `--live` | `automation/content_generator.py`, `automation/publishers.py`, `templates/wordpress/post_video.md` · `python -m automation.cli run-cycle --date YYYY-MM-DD --channel wp --dry-run` |
| **E05 — Instagram Stories Diarias (Cupos Reales + Stickers Manuales)** | **Diaria** (`Lun–Dom`), `06:45 h` (slot `stories_diarias`, `3–5` frames) | `config/cadence.json`, `config/studio*.json`, `config/channels*.json`, `data/topic_backlog.json`, `templates/instagram/stories_diarias.md`, `state/cadence_state.json`, `.env` (`META_IG_USER_ID`, `META_ACCESS_TOKEN` si `--live`) | `outbox/<YYYY-MM-DD>/ig_stories_diarias_<slug>.md`, `payloads/<YYYY-MM-DD>_ig_stories_diarias.json`, `audit.jsonl`; en `--live`: `POST /v25.0/{ig-user-id}/media` (`media_type="STORIES"`) -> `GET /v25.0/{cid}?fields=status_code` -> `POST /v25.0/{ig-user-id}/media_publish` | **Humano:** `cp_stories_live_spots` (verificar cupos reales de las `24` bicis antes de publicar y colocar stickers de ubicación/encuesta/enlace manualmente). **Técnicos:** prohíbe `caption`, `alt_text`, `scheduled_publish_time` y `published`; exige `image_url`/`video_url` HTTPS válido | `automation/cadence_engine.py`, `automation/content_generator.py`, `automation/publishers.py`, `templates/instagram/stories_diarias.md` · `python -m automation.cli run-cycle --date YYYY-MM-DD --channel ig --dry-run` |
| **E06 — Instagram Carousel 1-a-N (Saves y Sends)** | **2 veces/semana** (`Lunes` y `Viernes`), `12:30 h` (slot `feed_principal`) | Mismas entradas IG + `templates/instagram/carousel_slides.md`, array `carousel.slides` del tema (`7` slides) | `outbox/<YYYY-MM-DD>/ig_feed_principal_<slug>.md`, `payloads/<YYYY-MM-DD>_ig_feed_principal.json`, `audit.jsonl`; en `--live`: `N` llamadas `POST /v25.0/{ig-user-id}/media` (hijos) -> `POST` contenedor padre `CAROUSEL` -> polling `status_code=FINISHED` -> `POST /media_publish` | **Humanos:** verificar JPEG reales `<= 8 MB` en `wp-content/uploads/YYYY/MM/<slug>-slide-01..07.jpg` y atender DMs (`cp_dm_keyword_booking`). **Técnicos:** `2 <= children <= 10`, URLs HTTPS `.jpg`/`.jpeg`, `alt_text <= 950/1000`, caption `<= 2,200`, `<= 30` hashtags, `<= 20` `@mentions`, sin programación nativa | `automation/cadence_engine.py`, `automation/content_generator.py`, `automation/publishers.py`, `templates/instagram/carousel_slides.md` · `python -m automation.cli run-cycle --date 2026-11-23 --channel ig --dry-run` |
| **E07 — Instagram Reel Script (Grabación en Estudio Real)** | **3 veces/semana** (`Martes`, `Jueves` y `Sábado`), `12:30 h` (slot `feed_principal`) | Mismas entradas IG + `templates/instagram/reel_script.md`, campos `video` del tema (`reel_video_url_ejemplo`, `cover_url_ejemplo`, 4 escenas) | `outbox/<YYYY-MM-DD>/ig_feed_principal_<slug>.md`, `payloads/<YYYY-MM-DD>_ig_feed_principal.json`, `audit.jsonl`; en `--live`: `POST /v25.0/{ig-user-id}/media` (`media_type="REELS"`, `share_to_feed=true`) -> polling -> `POST /media_publish` | **Humano:** `cp_reel_studio_footage` (grabar video real vertical 9:16 en salón sin marcas de agua de TikTok) + `cp_dm_keyword_booking`. **Técnicos:** prohíbe `alt_text` y programación nativa; exige `video_url` HTTPS `.mp4`/`.mov` y `cover_url` JPEG HTTPS | `automation/cadence_engine.py`, `automation/content_generator.py`, `automation/publishers.py`, `templates/instagram/reel_script.md` · `python -m automation.cli run-cycle --date 2026-11-24 --channel ig --dry-run` |
| **E08 — Instagram Caption Hiperlocal (Imagen Única)** | **2 veces/semana** (`Miércoles` y `Domingo`), `12:30 h` (slot `feed_principal`) | Mismas entradas IG + `templates/instagram/caption_local.md`, campos `infografia` del tema | `outbox/<YYYY-MM-DD>/ig_feed_principal_<slug>.md`, `payloads/<YYYY-MM-DD>_ig_feed_principal.json`, `audit.jsonl`; en `--live`: `POST /v25.0/{ig-user-id}/media` (`media_type="IMAGE"`) -> polling -> `POST /media_publish` | **Humano:** confirmar fotografía real del estudio/infografía JPEG HTTPS y atender respuestas `PRUEBA`/`HORARIOS`/`BICI` (`cp_dm_keyword_booking`). **Técnicos:** `image_url` HTTPS `.jpg`/`.jpeg`, `alt_text <= 950/1000`, caption `<= 2,200`, `<= 30` hashtags | `automation/cadence_engine.py`, `automation/content_generator.py`, `automation/publishers.py`, `templates/instagram/caption_local.md` · `python -m automation.cli run-cycle --date 2026-11-25 --channel ig --dry-run` |
| **E09 — Facebook Page: Difusión de Artículo Blog (`post_articulo_blog`)** | **3 veces/semana** (`Lunes`, `Miércoles` y `Viernes`), `13:00 h` (slot `publicacion_diaria`) | `config/cadence.json`, `config/studio*.json`, `config/channels*.json`, `data/topic_backlog.json`, `templates/facebook/post_articulo_blog.md`, `state/cadence_state.json` (`today_wp_topic_id`), `.env` (`META_PAGE_ID`, `META_ACCESS_TOKEN` si `--live`) | `outbox/<YYYY-MM-DD>/fb_publicacion_diaria_<slug>.md`, `payloads/<YYYY-MM-DD>_fb_publicacion_diaria.json`, `audit.jsonl`; en `--live`: `POST /v25.0/{page-id}/feed` (`message`, `link=utm_fb_url`, `published=true`) | **Humano:** verificar que el artículo WP enlazado ya pasó `cp_wp_draft_review` a `publish` antes de compartir en vivo, y responder comentarios (`cp_dm_keyword_booking`). **Técnicos:** `cadence_engine.py` vincula `today_wp_topic_id` si no se compartió previamente; `link` HTTPS obligatorio; si se usa `scheduled_publish_time`, exige `10 min`–`30 días` en segundos UNIX + `published=false` | `automation/cadence_engine.py`, `automation/content_generator.py`, `automation/publishers.py`, `templates/facebook/post_articulo_blog.md` · `python -m automation.cli run-cycle --date 2026-11-23 --channel fb --dry-run` |
| **E10 — Facebook Page & Grupos: Post de Comunidad Local** | **2 veces/semana** (`Martes` y `Domingo`), `13:00 h` (slot `publicacion_diaria`) | Mismas entradas FB + `templates/facebook/post_comunidad_local.md` (`fb_gancho_comunidad`, `fb_pregunta_debate`, `studio_zona_influencia`) | `outbox/<YYYY-MM-DD>/fb_publicacion_diaria_<slug>.md`, `payloads/<YYYY-MM-DD>_fb_publicacion_diaria.json`, `audit.jsonl`; en `--live`: `POST /v25.0/{page-id}/feed` | **Humano:** publicar en grupos vecinales manualmente respetando reglas de administradores (sin volantes de precios) y atender DMs `< 30 min` (`cp_dm_keyword_booking`). **Técnicos:** `endpoint` en `{feed, photos, videos}`, `link` HTTPS, idempotencia `YYYY-MM-DD:fb:publicacion_diaria` | `automation/cadence_engine.py`, `automation/content_generator.py`, `automation/publishers.py`, `templates/facebook/post_comunidad_local.md` · `python -m automation.cli run-cycle --date 2026-11-24 --channel fb --dry-run` |
| **E11 — Facebook Evento Presencial de Rodada (`evento_rodada`)** | **2 veces/semana** (`Jueves` y `Sábado`), `13:00 h` (slot `publicacion_diaria`) | Mismas entradas FB + `templates/facebook/evento_rodada.md` (`fb_evento_titulo`, `fb_evento_horario`, `fb_evento_cupos`, `utm_fb_evento_url`) | `outbox/<YYYY-MM-DD>/fb_publicacion_diaria_<slug>.md`, `payloads/<YYYY-MM-DD>_fb_publicacion_diaria.json`, `audit.jsonl`; en `--live`: `POST /v25.0/{page-id}/feed` con `utm_fb_evento_url` (`utm_source=facebook_event`) | **Humano:** confirmar evento público en FB Events/GBP con portada `1200×628 px` y cupo real de `24` bicis + recordatorios T-24h/T-3h (`cp_dm_keyword_booking`). **Técnicos:** URL evento HTTPS (`utm_fb_evento_url`), validación de ventana de programación si se difiere | `automation/cadence_engine.py`, `automation/content_generator.py`, `automation/publishers.py`, `templates/facebook/evento_rodada.md` · `python -m automation.cli run-cycle --date 2026-11-26 --channel fb --dry-run` |
| **E12 — Reporte Semanal KPI y Retroalimentación Social -> Blog** | **Semanal** (`Domingo`), `20:00 h` (o cuando `>= 7` días desde `last_kpi_date`) | `data/sample_metrics.json` (o exportación semanal real), `config/studio*.json`, `config/cadence.json`, `templates/prompts/prompt_reporte_semanal.md` (para análisis LLM/validación) | `outbox/weekly_kpi_<YYYY-MM-DD>.md` y `.json` (via `weekly-report`), o `outbox/<YYYY-MM-DD>/weekly_kpi_<YYYY-MM-DD>.md/.json` (via `run-cycle --include-kpi` / `simulate`) | **Humano:** `cp_weekly_kpi_and_tokens` (cruzar con bitácora física de recepción, revisar `Sends/Reach`, `Show-up %`, vigencia de tokens e inyectar 3 objeciones a `topic_backlog.json`). **Técnicos:** validación numérica no negativa (`MetricsError`), umbrales automáticos de recomendación (`2.5%` Sends, `3.5%` Saves, `75%` Show-up, `2` WP/sem, `2.5%` WP CTA) | `automation/kpi_reporter.py` (`generate_weekly_report`), `automation/cli.py` (`_cmd_weekly_report` / `_execute_single_day`) · `python -m automation.cli weekly-report --metrics data/sample_metrics.json --date YYYY-MM-DD --out-dir outbox --dry-run` |
| **E13 — Simulación Multi-Día Aislada (Prueba de Cadencia)** | Bajo demanda antes de cambios de `cadence.json`, `topic_backlog.json` o paso a producción | `config/*.json`, `data/topic_backlog.json`, `data/sample_metrics.json`, `templates/**/*` | `<out_dir>/simulation_state.json` (aislado), `simulation_summary.json`, `simulation_summary.md`, carpetas `<YYYY-MM-DD>/` con todos los `.md`/`.html`/`.svg`/`payloads/`/`weekly_kpi_*`, y `<out_dir>/audit.jsonl` | **Técnicos:** ejecuta `live=False` e `include_kpi=True` durante `N >= 1` días sin tocar `state/cadence_state.json` productivo ni hacer red; verifica relación `2–3` días WP, `2` tareas IG/día, `1` tarea FB/día y `1` KPI dominical | `automation/cli.py` (`_cmd_simulate`), `automation/cadence_engine.py`, `automation/publishers.py` (`DryRunPublisher`) · `python -m automation.cli simulate --start-date 2026-11-24 --days 7 --out-dir outbox\simulation` |
| **E14 — Prompts de Razonamiento del Agente (`prompt_diario_agente`, `prompt_articulo_wp`, `prompt_atomizador_social`)** | Previo a `run-cycle` / al enriquecer `data/topic_backlog.json` con nuevas objeciones | `templates/prompts/prompt_diario_agente.md`, `prompt_articulo_wp.md`, `prompt_atomizador_social.md`, `config/studio*.json`, `config/cadence.json`, `data/topic_backlog.json` | Contexto de instrucciones renderizadas en memoria para el agente LLM (redacción/expansión de temas nuevos o revisión asistida); no se escriben como entregables en `outbox/` durante `run-cycle`/`simulate` | **Humano:** aprobar cualquier tema nuevo agregado a `data/topic_backlog.json` antes de publicar. **Técnicos:** `validators.py` renderiza los 3 prompts contra los `12` temas verificando cero stubs y cero tokens `{{...}}` sin resolver | `templates/prompts/prompt_diario_agente.md`, `prompt_articulo_wp.md`, `prompt_atomizador_social.md`, `automation/validators.py` (`check_templates`) · `python -m automation.cli validate --config-dir config --strict-secrets` |

---

## 4. Bucle Operativo Autónomo Paso a Paso y Recuperación Idempotente

### 4.1 Bucle Diario y Dominical (Windows Task Scheduler -> Revisión Humana)

1. **`06:30 h` (Lunes a Domingo — Arranque automático Windows Task Scheduler, sin `.ps1`):**
   - El programador ejecuta `python.exe -m automation.cli run-cycle --dry-run --out-dir outbox --state-file state/cadence_state.json` (o `--live` tras superar el checklist de producción) desde el `<WorkingDirectory>` `"c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico"`.
   - En **domingos**, se incluye `--include-kpi` (o corre la tarea dedicada `ClubSpinning_Reporte_Semanal` a las `20:00 h` con `weekly-report --metrics ... --out-dir outbox --dry-run`).
2. **Paso 1 — Validación y carga (`config_loader.py`):**
   - Resuelve `studio`, `cadence` y `channels` en `--config-dir` y lee `.env` (tolerando BOM UTF-8 y comillas simples/dobles). Si algún JSON contiene secretos literales o está malformado, aborta con código de salida `1` (`ConfigError` / `SecretInConfigError`) antes de tocar estado o red.
3. **Paso 2 — Cálculo de tareas e idempotencia (`cadence_engine.py`):**
   - Carga `state/cadence_state.json` (`CadenceState`).
   - Evalúa en orden: `wp` (cada 2–3 días), `ig` (`stories_diarias` `06:45` y `feed_principal` `12:30`), `fb` (`publicacion_diaria` `13:00`) y `kpi` (si `--include-kpi` y `--channel all`).
   - Cada tarea recibe su clave determinista `YYYY-MM-DD:<channel>:<slot>` (por ejemplo: `2026-11-24:ig:stories_diarias`).
   - Si la clave ya existe en `state.executed_keys`, `compute_due_tasks` la marca como `status="skipped_idempotent"` y `_execute_single_day` la omite por completo sin regenerar archivos ni duplicar publicaciones.
4. **Paso 3 — Renderizado, validación de plataforma y publicación (`content_generator.py` + `publishers.py`):**
   - Construye el contexto (`build_template_context`), renderiza la plantilla, genera HTML/SVG cuando es `wp`, arma el `api_payload` y ejecuta `validate_platform_constraints()`.
   - En `--dry-run`, `DryRunPublisher` escribe artefactos en `outbox/<YYYY-MM-DD>/`, payloads simulados en `outbox/<YYYY-MM-DD>/payloads/<YYYY-MM-DD>_<channel>_<slot>.json` y agrega una línea redactada en `outbox/audit.jsonl`.
   - En `--live`, `LivePublisher` verifica `verify_live_guard()`, realiza las llamadas HTTPS reales y registra el `remote_id` real y las respuestas redactadas.
5. **Paso 4 — Revisión humana y cierre en estudio (`06:45 h` – `20:00 h`):**
   - `06:40 h`: Recepción verifica cupos libres de las `24` bicis (`cp_stories_live_spots`) y prepara stickers en Stories.
   - Días WP (`Lun/Mié/Vie`): Editor revisa el borrador `status="draft"` en WordPress + infografía/embed (`cp_wp_draft_review`) antes de pasar a `publish`.
   - Días de Reel (`Mar/Jue/Sáb`): Confirmar que el clip real grabado en estudio (`cp_reel_studio_footage`) esté alojado en HTTPS antes de disparar `--live` para IG.
   - Continuo (`< 30 min`): Atención de DMs `PRUEBA`, `HORARIOS`, `BICI` y recordatorios `T-24h`/`T-3h` (`cp_dm_keyword_booking`).

### 4.2 Diferencias Exactas entre `DryRunPublisher` y `LivePublisher`

| Aspecto | `DryRunPublisher` (por defecto) | `LivePublisher` (`--live`) |
|---|---|---|
| **Llamadas de red** | Cero (`0`). Simula respuestas deterministas (`dryrun-<channel>-<hash10>`). | HTTPS reales vía `urllib.request.urlopen` con timeout `30 s` y hasta `3` intentos. |
| **WordPress (`wp`)** | Simula 2 pasos: `wp_upload_media` (`POST /wp-json/wp/v2/media` con `simulated_source_url`) + `wp_create_post` (`POST /wp-json/wp/v2/posts`). | Ejecuta **únicamente `wp_create_post`** (`POST /wp-json/wp/v2/posts`) sin auto-subir el SVG por API; además **sobrescribe `status="draft"`** cuando `PublishContext.allow_live_wp_publish` es `False` (comportamiento fijo del CLI `--live`). |
| **Instagram (`ig`)** | Simula IDs de hijos de carrusel (`1790000...`), contenedor padre (`179999...`/`179888...`), `status_code="FINISHED"` y `media_publish`. | Crea secuencialmente cada hijo de `CAROUSEL` capturando su `id` real, crea el contenedor padre, ejecuta polling `GET /{ver}/{cid}?fields=status_code` (`max_status_polls=5`, intervalo `1.0 s`) hasta `FINISHED` y llama `POST /{ver}/{ig_user_id}/media_publish`. |
| **Facebook (`fb`)** | Simula `POST /{ver}/{page_id}/feed|photos|videos` y guarda cuerpo redactado. | Ejecuta `POST /{ver}/{page_id}/feed|photos|videos` con `Bearer` token y guarda respuesta redactada. |

### 4.3 Esquema de `state/cadence_state.json`, Escritura Atómica y Recuperación

- **Esquema persistido (`cadence_engine.py:save_state`):**
  - `schema_version` (`1`), `last_wp_post_date`, `last_wp_topic_id`, `last_wp_cluster`, `last_kpi_date`, `executed_keys` (diccionario indexado por `YYYY-MM-DD:<channel>:<slot>` con `executed_at` UTC, `mode`, `channel`, `slot`, `topic_id`, `linked_wp_topic_id`, `content_hash` SHA-256, `artifact_paths`, `remote_id`) y `used_topics_by_channel` (listas por `"<channel>:<slot>"`).
- **Rotación sin agotamiento (`select_topic` + `mark_task_executed`):**
  - Cada slot (`wp:articulo_principal`, `ig:stories_diarias`, `ig:feed_principal`, `fb:publicacion_diaria`) lleva su propio historial. Al completar los `12` temas del backlog, reinicia el historial evitando repetir de forma inmediata el último tema utilizado (`last_id`).
- **Escritura atómica resistente a bloqueos de Windows/OneDrive (`atomic_write_text`):**
  - Crea un archivo temporal en el mismo directorio (`tempfile.mkstemp`), escribe UTF-8 con `newline="\n"`, ejecuta `flush()` + `os.fsync()` y reemplaza el destino con `os.replace()` reintentando hasta `3` veces (espera `0.05 s`) ante `PermissionError` temporal provocado por antivirus o sincronización de OneDrive; si falla, elimina el `.tmp` sin corromper el estado previo.
- **Recuperación tras fallo parcial:**
  - En `_execute_single_day`, `cli.py` pre-genera y valida todos los entregables pendientes (y en `--live` ejecuta `verify_live_guard()` sobre todos los canales debidos antes de abrir la primera conexión HTTP), ejecuta `mark_task_executed()` **después** de `publisher.publish()` y en `--live` persiste `save_state()` de forma incremental tras cada tarea completada (además del cierre del ciclo). Al volver a correr `run-cycle --date YYYY-MM-DD --channel all`, las tareas previas ya registradas se marcan `skipped_idempotent` y solo se reintentan las pendientes.

---

## 5. Manejo de Fallos, Reintentos y Guardrails de Seguridad

### 5.1 Las 4 Compuertas `--live`, Protección `draft` y Redacción de Secretos

1. **Bloqueo cuádruple en `verify_live_guard()` (`automation/publishers.py`):**
   - **Compuerta 1:** bandera explícita `--live` en CLI (`ctx.live == True`).
   - **Compuerta 2:** variable de entorno `ALLOW_LIVE_PUBLISH=true` (definida en `channels.live_publish_guard`).
   - **Compuerta 3:** `WP_BASE_URL` (desde `.env` o `channels.wordpress.base_url`) debe iniciar con `https://`.
   - **Compuerta 4:** las credenciales requeridas del canal destino (`WP_USERNAME` + `WP_APP_PASSWORD` para `wp`; `META_IG_USER_ID` + `META_ACCESS_TOKEN` para `ig`; `META_PAGE_ID` + `META_ACCESS_TOKEN` para `fb`) deben existir y **no** coincidir con patrones placeholder (`CHANGE_ME*`, `YOUR_*`, `REPLACE_ME*`, `TU_*`, `EJEMPLO_*`, `<...>`, `{{...}}`, `example...`).
   - Cualquier incumplimiento lanza `LiveGuardError` (código de salida `1`) antes de abrir una sola conexión de red.
2. **Candado adicional en WordPress:** En el CLI, `PublishContext.allow_live_wp_publish` permanece en `False`, garantizando que incluso con `--live` y `WP_DEFAULT_STATUS=publish`, toda entrada creada en WordPress quede en `status="draft"` para revisión humana.
3. **Redacción en logs y payloads (`redact_text`, `redact_data`, `collect_known_secrets`):**
   - Todas las cabeceras `Authorization`, claves sensibles (`password`, `token`, `secret`, `authorization`, `api_key`, `app_password`), valores conocidos de `.env` (`>= 4` caracteres) y patrones de tokens (`EAA...`, `sk-...`, `AIza...`, `ghp_...`, `Basic/Bearer ...`, credenciales en URL) se reemplazan por `***REDACTED***` antes de escribir `payloads/*.json` y `audit.jsonl`.

### 5.2 Política de Reintentos HTTP y Polling de Contenedores

- **`LivePublisher._http_json` (`automation/publishers.py`):**
  - Ejecuta hasta **3 intentos** (`range(3)`).
  - Ante `HTTPError` con código transitorio en **`{429, 500, 502, 503, 504}`**, respeta el encabezado numérico `Retry-After` (topado a **`5.0` segundos**) o aplica espera incremental (`1.0 s`, `2.0 s`).
  - Ante `URLError` (fallo temporal de DNS/red), reintenta hasta 2 veces (`1.0 s`, `2.0 s`).
  - Errores HTTP `4xx` no transitorios (`400`, `401`, `403`, `404`) o reintentos agotados lanzan `PublishError` de inmediato sin ocultar el error.
- **Polling de Instagram (`LivePublisher.publish`):**
  - Hasta `max_status_polls = 5` consultas con intervalo `status_poll_interval = 1.0 s` hacia `/{version}/{container_id}?fields=status_code`.
  - Si `status_code == "FINISHED"`, procede a `media_publish`; si es `"ERROR"` o `"EXPIRED"`, aborta de inmediato con `PublishError`; si sigue `"IN_PROGRESS"` al agotar los 5 intentos, lanza `PublishError` por timeout.

### 5.3 Matriz de Incidentes Técnicos (Sincronizada con `docs/04`)

| Síntoma / Error | Módulo / Capa | Causa raíz habitual | Recuperación verificada |
|---|---|---|---|
| **`LiveGuardError` al usar `--live`** | `publishers.py` | Falta `ALLOW_LIVE_PUBLISH=true`, `.env` conserva `CHANGE_ME_*` o `WP_BASE_URL` no usa `https://` | Validar `.env` real, correr `validate --strict-secrets` y confirmar HTTPS en `clubspinning.online` |
| **`401 Unauthorized` (`rest_not_logged_in`) en WP** | Neubox `.htaccess` / PHP `sodium` / AutoSSL | Apache/LiteSpeed recorta `Authorization`, falta `sodium` en MultiPHP o no hay HTTPS válido | Confirmar reglas `SetEnvIf` + `RewriteRule .* - [E=HTTP_AUTHORIZATION:%{HTTP:Authorization}]` en `.htaccess`, activar `sodium` y AutoSSL (`docs/04` Fase 1–2) |
| **`403 Forbidden` en `POST /wp-json/wp/v2/posts`** | Neubox ModSecurity WAF | Regla OWASP bloquea HTML/JSON del artículo | Diagnóstico de 2 min en cPanel ModSecurity -> reactivar WAF -> pedir *whitelist* de regla a soporte Neubox (`docs/04` § 2.2) |
| **Contenedor IG devuelve `ERROR`, `EXPIRED` o falla `validate_platform_constraints`** | `content_generator.py` / `publishers.py` / cPanel Hotlink | Imagen `.webp`/`.png`/`.svg` en vez de JPEG, `> 8 MB`, Hotlink Protection bloqueando a `facebookexternalhit/1.1`, envío de `alt_text` en Reel/Story o expiración `> 24 h` | Exportar JPEG `< 8 MB` en `4:5`–`1.91:1`, desactivar Hotlink Protection en cPanel, verificar `curl.exe -A "facebookexternalhit/1.1" -I https://clubspinning.online` y respetar exclusión de `alt_text` en Reels/Stories |
| **`PlatformConstraintError` en programación FB** | `content_generator.py` | `scheduled_publish_time` en milisegundos (`>= 10_000_000_000`), `published` distinto de `False` o fuera de `[now+600s .. now+30d]` | Enviar entero UNIX en **segundos**, `published=false` y ventana entre `10 min` y `30 días` |
| **`No module named automation` en Task Scheduler** | Windows Task Scheduler | Tarea creada con `schtasks /create` sin `<WorkingDirectory>`, arrancando en `C:\Windows\System32` | Configurar **Iniciar en** en `taskschd.msc` o `<WorkingDirectory>c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico</WorkingDirectory>` en XML (`docs/04` Fase 5) |
| **Fallo `curl` o `.ps1` en PowerShell** | Terminal Windows | `curl` es alias de `Invoke-WebRequest` y `ExecutionPolicy` bloquea `.ps1` | Usar `curl.exe` (con `--%` para JSON) y ejecutar `python.exe -m automation.cli` directamente |

### 5.4 Guardrails Editoriales y Operativos (Línea Roja — Alineados con `docs/01` y `docs/02`)

1. **Cero publicación automática a producción en WordPress sin revisión humana:** Mantener `WP_DEFAULT_STATUS=draft` y `cp_wp_draft_review` antes de promover artículos a `publish`.
2. **Cero `.mp4`/`.mov` o respaldos locales en Neubox:** Toda carga de video en el blog va por embed externo (`youtube-nocookie.com` / IG Reel) y los respaldos van a Google Drive/S3 para mantener inodos `< 25,000/año` (cuota `< 300,000`).
3. **Cero contenido sintético engañoso o marcas de agua:** Reels con grabación real en el estudio (`cp_reel_studio_footage`), Stories confirmando cupos reales de `24` bicis (`cp_stories_live_spots`), cero marcas de agua de TikTok/CapCut y cero grupos de intercambio ("pods") o compra de seguidores.
4. **Cero promesas médicas o de pérdida de peso milagrosa:** Comunicar beneficios reales de cardio sin impacto, energía, constancia y comunidad local.
5. **Cero exposición de credenciales o estado productivo durante pruebas:** Nunca versionar `.env`, `*.local.json`, `outbox/` ni `state/`; usar siempre `--dry-run` o `simulate` con directorios aislados antes de pasar cambios a operación.
