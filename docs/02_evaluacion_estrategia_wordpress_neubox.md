# Evaluación Objetiva y Estrategia Editorial de WordPress en `clubspinning.online` (Hosting Reseller Neubox)

> **Propósito del documento:** Evaluar con rigor técnico y financiero si conviene montar **WordPress** en `clubspinning.online` aprovechando un plan **Hosting Reseller en Neubox** ya contratado (Requerimiento R2 / Features F2 y F3), definir los estándares de formatos y conversión presencial para la cadencia editorial cada **2 a 3 días**, y diseñar el ciclo bidireccional (*flywheel*) entre el blog y las redes sociales (`docs/01_plan_crecimiento_fb_ig.md`).
>
> **Alcance del documento:** Aquí se cubre la evaluación objetiva, el veredicto y la estrategia editorial/de formatos. La guía técnica paso a paso de configuración en WHM/cPanel, `.htaccess`, ModSecurity, Meta Business Portfolio y ejecución en Windows se encuentra en `docs/04_guia_configuracion_despliegue.md`.

---

## 1. Resumen Ejecutivo y Veredicto Rápido

| Dimensión | Evaluación / Definición |
|---|---|
| **Objetivo de negocio** | Captar tráfico orgánico local e informacional para convertir lectores en asistentes presenciales a clases de spinning en estudio físico. |
| **Infraestructura disponible** | Plan Hosting Reseller (WHM / cPanel) ya contratado en **Neubox** + dominio `clubspinning.online`. |
| **Veredicto oficial** | **SÍ CONDICIONAL** (puntuación ponderada **8.65 / 10** frente a **6.65 / 10** de Landing Estática y **6.10 / 10** de Solo Redes Sociales). |
| **Costo incremental de servidor** | **$0 MXN adicionales en hosting** al aislar `clubspinning.online` en su propia cuenta cPanel dentro del reseller existente (solo renovación de dominio y, si supera la cuota gratuita, SMTP transaccional externo). |
| **Compromiso operativo realista** | **1.5 a 2.5 horas/mes** de mantenimiento técnico preventivo + **15 a 20 minutos** de revisión editorial humana por cada artículo (3 artículos/semana). |
| **Condición crítica de éxito** | Desplegar una arquitectura **ligera y controlada** (sin constructores pesados ni videos MP4 locales) y validar `/wp-json/` + inodos antes de lanzar. |

---

## 2. Evaluación Objetiva: WordPress en Neubox Reseller vs. Alternativas

### 2.1 Matriz Comparativa Ponderada (100%)

Para evitar sesgos tecnológicos, evaluamos las tres opciones reales para un estudio físico de spinning usando seis criterios ponderados según impacto en **asistencia presencial**, **operación cada 2–3 días** y **compatibilidad con automatizaciones (R3)**:

| Criterio de evaluación | Peso | (A) WordPress Ligero en Neubox Reseller | (B) Landing Estática (HTML / Hugo / Astro) | (C) Solo Redes Sociales (IG / FB / WhatsApp) |
|---|---|---|---|---|
| **1. SEO local compuesto (`ExerciseGym` + intención informacional/transaccional)** | **25%** | **9/10 (`2.25`)** — Artículos evergreen, categorías locales, Schema nativo y sinergia con Google Business Profile. | **6/10 (`1.50`)** — Buena ficha local rápida, pero sin motor editorial ágil para publicar cada 2–3 días. | **2/10 (`0.50`)** — Sin dominio propio ni posicionamiento profundo en Google Search. |
| **2. Velocidad y flujo editorial (cadencia cada 2–3 días / 3 posts/sem)** | **20%** | **9/10 (`1.80`)** — Editor por bloques, taxonomías, borradores (`draft`) y programación (`future` vía cron real). | **4/10 (`0.80`)** — Requiere compilar y desplegar código en cada artículo, imagen o ajuste de horario. | **7/10 (`1.40`)** — Publicación ágil, pero vida útil corta (<48 h de visibilidad en feed). |
| **3. Conversión a estudio físico presencial (CTAs, horarios, WhatsApp UTM)** | **20%** | **9/10 (`1.80`)** — Cajas CTA contextuales, tablas de horarios, mapa y enlaces prellenados a WhatsApp con UTM. | **8/10 (`1.60`)** — Excelente embudo único de aterrizaje, aunque con menor nutrición educativa para principiantes. | **7/10 (`1.40`)** — Embudo DM ágil, pero fricción si el usuario quiere consultar precios, ubicación y FAQ juntos. |
| **4. Costo incremental (hosting $0 vs. mantenimiento técnico)** | **15%** | **8/10 (`1.20`)** — $0 extra en reseller; exige ~1.5–2.5 h/mes de higiene, parches y control de inodos. | **9/10 (`1.35`)** — $0 extra en reseller; mantenimiento de seguridad prácticamente nulo. | **10/10 (`1.50`)** — $0 hosting y cero mantenimiento web. |
| **5. Integración automatizada (R3) + Origen HTTPS para Meta IG/FB API** | **10%** | **9/10 (`0.90`)** — WP REST API nativo (`/wp-json/wp/v2/`) + `wp-content/uploads` HTTPS para `image_url` de IG y Open Graph de FB. | **4/10 (`0.40`)** — Sin API de CMS nativa; exige pipeline CI/CD propio para crear contenido y publicar medios. | **3/10 (`0.30`)** — Sin servidor HTTPS propio para alojar imágenes JPEG exigidas por IG Graph API. |
| **6. Riesgo técnico y consumo de recursos en Neubox (inodos/WAF/correo)** | **10%** | **7/10 (`0.70`)** — Controlable con stack mínimo; alto riesgo si se instalan backups locales, MP4s o plugins pesados. | **10/10 (`1.00`)** — Huella mínima (<500 inodos), sin base de datos ni reglas WAF sobre `POST`. | **10/10 (`1.00`)** — Riesgo de hosting nulo, aunque con dependencia total del algoritmo de Meta. |
| **Puntuación Total Ponderada** | **100%** | **8.65 / 10 (Opción Recomendada)** | **6.65 / 10 (Plan B / Reversión)** | **6.10 / 10 (Canal Complementario)** |

### 2.2 Análisis Honesto de Costos Incrementales y Retorno Local (ROI)

- **Costo monetario adicional:** **$0 MXN en servidor**, porque el plan reseller WHM/cPanel en Neubox ya está pagado y permite crear una cuenta cPanel dedicada para `clubspinning.online`. El único costo externo opcional aparece si el volumen de correos transaccionales supera el nivel gratuito de un proveedor SMTP externo (Brevo o Amazon SES cubren con holgura miles de correos mensuales en sus planes iniciales/económicos).
- **Costo en tiempo operativo:**
  - **Mantenimiento técnico:** `1.5 a 2.5 horas al mes` (aplicar actualizaciones menores de WordPress/plugins en entorno probado, revisar el medidor de inodos en cPanel, depurar imágenes huérfanas y confirmar respaldos fuera del servidor).
  - **Revisión editorial humana:** `15 a 20 minutos` por artículo generado o asistido por el agente (`automation/`), verificando tono local, precisión de horarios y fotografías reales del estudio.
- **Criterio financiero honesto:** En un estudio boutique de spinning, **convertir apenas 1 o 2 alumnos recurrentes al mes** desde búsquedas en Google o desde lectores de artículos que pulsan el botón de WhatsApp amortiza sobradamente el tiempo de mantenimiento. Por el contrario, si el estudio no va a sostener al menos 2 publicaciones por semana ni atender mensajes de WhatsApp en menos de 15 minutos, WordPress se convierte en carga técnica innecesaria y conviene usar directamente la **Opción B (Landing Estática)**.

### 2.3 SEO Local y Schema Estructurado (`ExerciseGym`)

Las redes sociales capturan **demanda pasiva** (personas navegando Reels que descubren el estudio por casualidad); el blog de `clubspinning.online` captura **intención activa** (*"clases de spinning en Col. Del Valle"*, *"qué llevar a mi primera clase de indoor cycling"*, *"spinning para bajar el estrés sin lastimar rodillas"*).

Para que Google y los motores de respuesta identifiquen inequívocamente el negocio físico, el sitio debe implementar datos estructurados **JSON-LD** respetando la jerarquía oficial de Schema.org (`Thing → Organization → LocalBusiness → SportsActivityLocation → ExerciseGym`). Declarar `@type: "ExerciseGym"` hereda automáticamente las propiedades de `SportsActivityLocation` y `LocalBusiness` sin duplicar tipos conflictivos, y debe mantener coherencia absoluta de **NAP** (*Name, Address, Phone*) con Google Business Profile:

```json
{
  "@context": "https://schema.org",
  "@type": "ExerciseGym",
  "name": "Club Spinning Studio",
  "url": "https://clubspinning.online/",
  "image": "https://clubspinning.online/wp-content/uploads/2026/11/salon-club-spinning.jpg",
  "telephone": "+525500000000",
  "priceRange": "$$",
  "address": {
    "@type": "PostalAddress",
    "streetAddress": "Av. División del Norte 1420, Col. Del Valle, Benito Juárez",
    "addressLocality": "Ciudad de México",
    "addressRegion": "CDMX",
    "postalCode": "03100",
    "addressCountry": "MX"
  },
  "geo": {
    "@type": "GeoCoordinates",
    "latitude": 19.3712,
    "longitude": -99.1654
  },
  "openingHoursSpecification": [
    {
      "@type": "OpeningHoursSpecification",
      "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
      "opens": "06:00",
      "closes": "20:45"
    },
    {
      "@type": "OpeningHoursSpecification",
      "dayOfWeek": ["Saturday"],
      "opens": "07:30",
      "closes": "11:15"
    },
    {
      "@type": "OpeningHoursSpecification",
      "dayOfWeek": ["Sunday"],
      "opens": "08:30",
      "closes": "10:45"
    }
  ],
  "sameAs": [
    "https://www.instagram.com/clubspinning.online/",
    "https://www.facebook.com/clubspinning.online/"
  ]
}
```
*(Nota: el teléfono `+525500000000` y coordenadas exactas se actualizan con los datos reales de `config/studio.example.json` al pasar a producción.)*

### 2.4 Riesgos y Límites Reales del Hosting Reseller en Neubox (y Mitigación)

Montar WordPress en un entorno cPanel reseller compartido exige respetar las restricciones reales de infraestructura para no sufrir suspensiones, errores `503`/`508` ni bloqueos de API:

| Riesgo / Límite en Neubox Reseller | Parámetro real verificado | Qué pasa si se ignora | Mitigación obligatoria |
|---|---|---|---|
| **1. Cuota de Inodos por cPanel** | Planes estándar parten de **~250,000 a 300,000 inodos** (cada archivo, carpeta, miniatura WP, archivo de caché, backup local y correo IMAP cuenta como 1 inodo). | Superar el límite bloquea escritura en disco, rompe sesiones PHP y genera errores `503`/`508`. Sin control (8 miniaturas por foto + backups locales + caché + correo), se superan **180,000+ inodes** rápido. | Usar **SVG inline / WebP**, desactivar miniaturas innecesarias, limitar `WP_POST_REVISIONS = 3`, prohibir backups locales y no alojar MP4s. Proyección controlada: **< 25,000 inodos al año** (<10% de cuota). |
| **2. Límite de Correos Salientes** | **100 a 400 correos/hora** según nivel de plan (**~300 correos/hora** típico) y máximo de **~35 rebotes/hora**. | Enviar boletines masivos desde WP o PHP `mail()` provoca bloqueos de dominio por spam o fallos en formularios de contacto. | Prohibido enviar newsletters desde cPanel. Usar **WP Mail SMTP** conectado a proveedor externo (Brevo o Amazon SES) con SPF/DKIM/DMARC. |
| **3. Reglas ModSecurity WAF** | Reglas OWASP activas en el servidor. | Peticiones `POST /wp-json/wp/v2/posts` con HTML, embeds o JSON complejos pueden recibir **`403 Forbidden`**. | Probar `POST` real con `curl.exe`; si da `403`, diagnosticar brevemente en cPanel y solicitar *whitelist* de regla exacta a soporte Neubox (sin dejar el WAF apagado). |
| **4. Servidor LiteSpeed vs Apache + Cabecera `Authorization`** | Según el nodo reseller, corre CloudLinux/Apache o LiteSpeed; CGI/FastCGI puede recortar `Authorization`. | Instalar `LiteSpeed Cache` sobre Apache desperdicia optimización; perder `Authorization` devuelve **`401 Unauthorized`** en Application Passwords. | Verificar cabecera `Server:` con `curl.exe -I` antes de elegir caché (`LiteSpeed Cache` vs `WP Super Cache`) e incluir `SetEnvIf` + `RewriteRule` `HTTP_AUTHORIZATION` en `.htaccess`. |
| **5. PHP `sodium` y `WP-Cron` Virtual** | MultiPHP `8.2 / 8.3` disponible; tráfico bajo en blog nuevo afecta al cron virtual de WP. | Sin extensión `sodium`, Application Passwords puede fallar bajo OPcache/JIT (`401`); sin visitas exactas, las publicaciones `future` fallan con *Missed schedule*. | Activar PHP `8.2/8.3` + `sodium`, configurar `DISABLE_WP_CRON = true` y crear un **Cron real en cPanel** cada 15–30 minutos con `>/dev/null 2>&1`. |
| **6. Aislamiento en WHM** | Varias cuentas cPanel bajo un mismo WHM Reseller. | Mezclar `clubspinning.online` en el mismo cPanel que sitios de terceros contagia inodos, consumo I/O y brechas de seguridad. | Crear un paquete y una **cuenta cPanel exclusiva** solo para `clubspinning.online`. |

### 2.5 Veredicto Inequívoco y Escenario Explícito de Reversión

El veredicto es **SÍ CONDICIONAL**: conviene montar WordPress en `clubspinning.online` sobre tu hosting reseller en Neubox **únicamente si se cumplen las 6 condiciones no negociables siguientes**:

1. **Cuenta cPanel aislada y AutoSSL HTTPS activo** exclusivamente para `clubspinning.online`.
2. **Stack mínimo y ligero** (tema de bloques limpio como GeneratePress/Kadence/Astra + máximo 6–8 plugins esenciales; cero maquetadores pesados como Elementor/Divi).
3. **Cero archivos de video `.mp4`/`.mov` y cero respaldos almacenados dentro de cPanel** (embeds externos y respaldos automáticos hacia Google Drive o Amazon S3).
4. **WP REST API verificado al 100%** (PHP `8.2/8.3` + `sodium`, `.htaccess` `HTTP_AUTHORIZATION`, acceso libre de `facebookexternalhit` en `uploads/` y ModSecurity sin bloquear `/wp-json/wp/v2/`).
5. **Correo transaccional externalizado** vía `WP Mail SMTP` + Brevo/SES (cero envíos masivos desde el hosting).
6. **Cron real en cPanel** cada 15–30 minutos con `DISABLE_WP_CRON = true`.

#### Cuándo Revertir al Plan B (Landing Estática + Solo Redes + GBP)

Ejecuta la reversión inmediata hacia una **Landing Estática en HTML/Astro** (<500 inodos en el mismo cPanel) si se dispara cualquiera de estos **3 umbrales objetivos**:
- **Disparador 1 (Capacidad de servidor):** El nodo o cuenta supera el **80% de su cuota de inodos** o registra errores `HTTP 508` recurrentes antes o durante los primeros 60 días.
- **Disparador 2 (Bloqueo irreversible de API):** Soporte de Neubox rechaza agregar excepción de ModSecurity para `POST /wp-json/wp/v2/posts` o bloquea el encabezado `Authorization` de forma permanente (impidiendo operar R3).
- **Disparador 3 (Abandono editorial):** El ritmo de publicación cae por debajo de **1 artículo cada 15 días durante 2 meses consecutivos**.

En caso de reversión, exporta únicamente 3 páginas estáticas de alta conversión (Inicio con Schema `ExerciseGym`, Horarios/Ubicación y Primera Clase Muestra con botón de WhatsApp UTM) y concentra el 100% de la cadencia periódica en Instagram, Facebook y Google Business Profile.

---

## 3. Estrategia Editorial Cada 2–3 Días (3 Artículos/Semana) y 4 Clústeres SEO Locales

### 3.1 Regla de Cadencia cada 2–3 Días (48–72 horas)

La cadencia óptima es de **3 artículos semanales publicados los lunes, miércoles y viernes** (`12 a 13 artículos al mes`), alineada 1:1 con `config/cadence.json` (`wp_min_interval_days: 2`, `wp_max_interval_days: 3`):
- Mantiene al sitio en crecimiento constante frente a Google sin disparar el uso de base de datos ni inodos.
- Deja una ventana exacta de **48 a 72 horas** entre artículo y artículo para que el equipo o el agente automatizado atomice cada pieza en Carousels, Reels, Stories y Posts de Facebook sin canibalizar la atención.

### 3.2 Los 4 Clústeres SEO Locales (Slugs Canónicos para WP y `data/topic_backlog.json`)

Todo el contenido del blog se organiza en **4 categorías/clústeres** diseñados para responder dudas reales y empujar hacia la reserva presencial:

| Slug WP / ID en `data/topic_backlog.json` | Nombre visible | Intención de búsqueda del lector | Ejemplos de palabras clave locales | Mecanismo de conversión presencial |
|---|---|---|---|---|
| `principiantes-tecnica` (`principiantes_tecnica`, cat. ID `2`) | **Principiantes y Técnica (Cero Miedo)** | Resolver ansiedad e inseguridad antes de pisar el salón por primera vez. | *"primera clase de spinning consejos"*, *"cómo ajustar bici de spinning estatura"*, *"qué tenis usar en indoor cycling"* | Invitación a llegar **15 min antes** para ajuste personalizado de bicicleta por el instructor. |
| `salud-rendimiento` (`salud_rendimiento`, cat. ID `3`) | **Salud, Ciencia y Rendimiento** | Validar beneficios reales (cardio, estrés, rodillas) sin promesas milagrosas. | *"spinning vs correr impacto en rodillas"*, *"cuántas calorías se queman en spinning 45 minutos"*, *"beneficios cardiovasculares indoor cycling"* | Prueba de sesión de **bajo impacto articular** regulando resistencia por zonas personales. |
| `guia-local-comunidad` (`guia_local_comunidad`, cat. ID `4`) | **Guía Local y Comunidad** | Búsqueda geográfica directa lista para comparar y asistir hoy. | *"clases de spinning en Col. Del Valle"*, *"spinning cerca de mí antes de trabajar"*, *"estudio de spinning con regaderas y estacionamiento"* | Tabla de turnos reales, pin de Google Maps, detalles de acceso y **WhatsApp prellenado**. |
| `musica-mindset-retos` (`musica_mindset_retos`, cat. ID `5`) | **Música, Mindset y Retos** | Buscar motivación emocional, constancia de 30 días o plan social con amigos. | *"cómo mantener constancia en spinning"*, *"beneficios del spinning en grupo con música"*, *"retos de 30 días indoor cycling"* | Reto de primera semana o mecánica **"Invita a tu dupla"** para apartar dos bicis juntas. |

---

## 4. Especificación Exacta de Formatos de Contenido y Conversión Presencial

Cada formato definido en este plan corresponde exactamente a las plantillas automatizables ubicadas en `templates/wordpress/`:

### 4.1 Artículo Educativo Escaneable (`templates/wordpress/articulo_educativo.md`)
- **Extensión:** **900 a 1,400 palabras**.
- **Anatomía obligatoria:**
  1. `H1` orientado a beneficio concreto y/o ubicación local.
  2. **Caja de resumen inicial ("Lo esencial en 30 segundos")** con 3 viñetas directas.
  3. Subtítulos `H2` cada 200–300 palabras, párrafos breves (máx. 3–4 líneas), listas y al menos **1 tabla comparativa** o lista paso a paso.
  4. **Micro-CTA intermedio** (a mitad del artículo) invitando a probar el tema en una clase presencial.
  5. **Bloque FAQ** (3 a 5 preguntas reales) al final del contenido.
  6. **Caja CTA final presencial** con botón de reserva y enlace directo a WhatsApp.

### 4.2 Infografías Ligeras (`templates/wordpress/post_infografia.md` + `infografia_base.svg`) — Regla Dual de Activos

Para resolver simultáneamente la **eficiencia de inodos en Neubox** y los **requisitos estrictos de la API de Meta**, toda infografía sigue una **regla dual obligatoria**:

1. **Versión Web (dentro del artículo de `clubspinning.online`):**
   - Usar **SVG inline** embebido en el HTML del post o una imagen **WebP optimizada (`<= 80 KB`, máx. 1,200 px de ancho)**.
   - *Ventaja técnica:* Carga instantánea en móvil, nitidez vectorial perfecta y **cero explosión de miniaturas/inodos** en disco.
2. **Versión Sindicación Social (Meta Graph API y Open Graph):**
   - Generar un archivo acompañante en formato **JPEG (`<= 8 MB`, perfil sRGB, `1080×1350 px` relación `4:5` para Instagram y `1200×630 px` para `og:image` de Facebook)** subido vía `POST /wp-json/wp/v2/media`.
   - *Motivo crítico:* La Instagram Graph API **rechaza archivos SVG, WebP y PNG** en el parámetro `image_url`; exige exclusivamente **JPEG público por HTTPS**.

### 4.3 Videos Embebidos Externos (`templates/wordpress/post_video.md`)
- **Prohibición estricta:** **NUNCA subir archivos `.mp4` o `.mov` propios a `wp-content/uploads/`** en el hosting reseller de Neubox (devoran almacenamiento, ancho de banda y procesos PHP).
- **Implementación correcta:** Alojar el video externamente en **YouTube / YouTube Shorts** (usando dominio privado `youtube-nocookie.com`) o embeber el **Instagram Reel oficial** ya publicado, acompañado obligatoriamente de una **transcripción o guía escrita de 400 a 700 palabras** debajo del reproductor para posicionamiento SEO y lectura sin audio.

### 4.4 Bloques FAQ + Datos Estructurados (`FAQPage`)
- Incluir de **3 a 5 objeciones reales de primer ingreso** (*"¿Necesito condición previa?"*, *"¿Prestan zapatos o puedo ir con tenis?"*, *"¿Qué pasa si me duelen las rodillas?"*) en bloques `<details>` o subtítulos `H3` limpios con marcado JSON-LD `FAQPage`.
- *Matiz técnico honesto:* Aunque Google redujo desde 2023 la visualización automática de *rich snippets* de FAQ en resultados generales, mantener preguntas y respuestas explícitas mejora la legibilidad móvil, captura búsquedas de cola larga y facilita la citación por motores de respuesta e IA.

### 4.5 Cajas CTA de Conversión Presencial (Tráfico Web → Bici Física)

Todo artículo debe cerrar con una caja visual diferenciada que conecte la lectura con una acción inmediata:
- **Botón primario (Reserva con UTM dinámico por artículo — token `{{utm_wp_url}}`):**
  `https://clubspinning.online/clase-prueba/?utm_source=wordpress&utm_medium=organic&utm_campaign={{topic_slug}}`
- **Botón secundario (WhatsApp Click-to-Chat con mensaje contextual — token `{{whatsapp_cta_url}}`):**
  `https://wa.me/525500000000?text=Hola%2C%20quiero%20informaci%C3%B3n%20de%20mi%20clase%20de%20prueba%20(PRUEBA)%20desde%20{{topic_slug}}`
  *(Nota: las plantillas de `templates/wordpress/*.md` y `automation/content_generator.py` sustituyen los tokens `{{topic_slug}}`, `{{utm_wp_url}}`, `{{whatsapp_cta_url}}` y `{{studio_whatsapp_e164}}` a partir de `config/studio.example.json` y `data/topic_backlog.json`; el número `+525500000000` mostrado en las URLs ilustrativas es de ejemplo.)*

### 4.6 Formatos Adicionales de Alta Conversión Local
- **Checklist interactivo de las primeras 3 rodadas:** Lista ligera en HTML dentro de la página (casillas CSS/JS mínimo, sin generar archivos por visitante) con qué empacar, a qué hora llegar y qué esperar en el salón.
- **Tabla comparativa de horarios, niveles y paquetes:** Ayuda al lector local a elegir entre turno matutino (`06:00–08:30`), vespertino (`18:00–20:00`) o fin de semana.
- **Mini-guía de acceso físico al estudio:** Referencias peatonales exactas, opciones de estacionamiento, bicicletero, regaderas y lockers para eliminar la incertidumbre previa a la primera visita.

---

## 5. Calendario Editorial Modelo de 2 Semanas (Cadencia cada 2–3 Días = 6 Artículos)

Calendario listo para cargar en `data/topic_backlog.json` y ejecutar en ciclo continuo de lunes, miércoles y viernes:

| Semana / Día | Clúster SEO | Formato WP | Título listo para producción | Activo visual dual (Web + Social) | CTA presencial |
|---|---|---|---|---|---|
| **Sem 1 — Lunes (Día 1)** | `principiantes-tecnica` | `articulo_educativo` + Checklist | *"Primera clase de spinning sin miedo: guía completa de ajuste de bici, ropa y ritmo"* | Infografía 4 puntos de ajuste (**SVG inline** en web + **JPEG 4:5** en IG) | Pase primera clase con ajuste guiado 15 min antes |
| **Sem 1 — Miércoles (Día 3)** | `salud-rendimiento` | `post_infografia` | *"¿Cuántas calorías se queman en 45 minutos de spinning? Mitos, zonas de esfuerzo y realidad"* | Infografía comparativa de zonas (**SVG** web + **JPEG 4:5** IG + **1200×630** OG) | Agenda sesión de prueba según tu nivel actual |
| **Sem 1 — Viernes (Día 5)** | `guia-local-comunidad` | `articulo_educativo` + Tabla horarios | *"Dónde hacer spinning en Col. Del Valle: horarios, acceso y cómo elegir estudio presencial"* | Tarjeta mapa y turnos (**WebP <=80 KB** web + **JPEG** IG/FB) | Compara horarios disponibles hoy por WhatsApp |
| **Sem 2 — Lunes (Día 8)** | `principiantes-tecnica` | `post_video` (Embed YT/IG + 550 palabras) | *"3 errores de postura en la bici de spinning que te quitan potencia (y cómo corregirlos en 30 s)"* | Video embebido `youtube-nocookie.com` + portada **JPEG 1200×630** | Corrige tu técnica en vivo con nuestros coaches |
| **Sem 2 — Miércoles (Día 10)** | `musica-mindset-retos` | `articulo_educativo` | *"Cómo lograr el hábito del cardio en 30 días: el poder de rodar en grupo y con música"* | Calendario reto 12 rodadas (**SVG** web + **Carousel JPEG 4:5**) | Reto primera semana + mecánica *"Invita a tu dupla"* |
| **Sem 2 — Viernes (Día 12)** | `salud-rendimiento` | `post_infografia` | *"Spinning vs. correr en calle: impacto en rodillas, resistencia y recuperación semanal"* | Infografía comparativa articular (**SVG** web + **JPEG 4:5**) | Prueba cardio intenso de bajo impacto en estudio |

---

## 6. Conexión Bidireccional Blog ↔ Redes Sociales (El Flywheel de Crecimiento)

El verdadero valor de `clubspinning.online` dentro del ecosistema orgánico surge cuando el blog y las redes operan como un circuito retroalimentado en ambas direcciones:

### 6.1 Flujo 1-a-N (Blog → Redes Sociales)

Por cada artículo publicado los **lunes, miércoles o viernes**, se derivan automáticamente hasta **4 activos sociales** coordinados con `docs/01_plan_crecimiento_fb_ig.md`:

1. **Artículo WordPress (Día 0 — estado `draft` → validación humana → `publish`):** URL canónica `https://clubspinning.online/<slug>/` con etiquetas Open Graph completas y cajas CTA con UTM.
2. **Carousel de Instagram (Día 0 o Día +1):** Máximo **10 slides** (tope duro de la IG Graph API; ideal **6 a 8 slides JPEG `1080×1350 px`**). Slide 1 gancho visual, slides 2–6 síntesis accionable y último slide con llamado a comentar/enviar DM (`PRUEBA` o `BICI`).
3. **Reel en Instagram y Facebook (Día +1 o Día +2):** Guion breve de **20 a 35 segundos** grabado en el salón físico resumiendo el hallazgo principal del artículo + CTA a DM o reserva.
4. **Story de Distribución con Sticker de Enlace (Día 0 o +1):** Secuencia de 2 a 3 frames (encuesta de curiosidad + resumen visual + sticker de enlace directo al artículo con `utm_source=instagram&utm_medium=story&utm_campaign=<slug>`).
5. **Publicación en Página de Facebook (Día 0):** Resumen comunitario de 3–4 líneas + URL con `utm_source=facebook&utm_medium=organic&utm_campaign=<slug>` aprovechando la tarjeta Open Graph automática y la programación nativa de FB (`10 min` a `30 días` en segundos UNIX con Page Access Token).

### 6.2 Rol Técnico Crítico de la WordPress Media Library HTTPS para Meta Graph API

La **Instagram Graph API** no acepta archivos binarios subidos directamente desde una PC ni enlaces locales: exige una **URL pública por HTTPS** apuntando a un **JPEG `<= 8 MB`**. WordPress resuelve este cuello de botella sin pagar un CDN o almacenamiento externo adicional:

```text
Archivo JPEG optimizado (< 8 MB, 4:5 o 1:1)
   │
   ▼  POST https://clubspinning.online/wp-json/wp/v2/media (Basic Auth Application Password)
WordPress Media Library devuelve `source_url`:
"https://clubspinning.online/wp-content/uploads/2026/11/infografia-ajuste-bici.jpg"
   │
   ├──► Instagram Graph API: POST /{ig-user-id}/media (image_url = source_url)
   └──► Facebook Open Graph: og:image = source_url (1200×630 px para enlaces de blog)
```

**Checklist obligatorio en Neubox para evitar fallos en Meta:**
- **AutoSSL válido y vigente** (sin certificados autofirmados ni cadenas intermedias rotas).
- **Hotlink Protection DESACTIVADO** en cPanel (o configurado con excepción explícita para `facebook.com`, `instagram.com` y `clubspinning.online`).
- **ModSecurity sin bloquear al rastreador `facebookexternalhit/1.1`** ni peticiones desde servidores de Meta hacia `/wp-content/uploads/`.
- **Formato estricto JPEG** en todas las URLs enviadas a `image_url` de Instagram Graph API (nunca entregar `.webp`, `.png` o `.svg` en ese campo).

### 6.3 Flujo Inverso (Redes Sociales → Blog)

1. **Minería dominical de objeciones (DMs + Encuestas + Comentarios):** Cada domingo, las 2 o 3 dudas más repetidas por prospectos en Instagram DM, encuestas de Stories o grupos de Facebook (*"¿Puedo empezar si tengo sobrepeso o hace años no hago ejercicio?"*, *"¿Qué hago si me canso a mitad de la rodada?"*) se redactan como nuevos títulos en `data/topic_backlog.json` para responderse a fondo en el blog la semana siguiente.
2. **Incrustación de Reels de alto rendimiento dentro del blog:** Cuando un Reel del estudio supera el promedio semanal de *Sends per Reach* o *Watch Time*, se incrusta dentro del artículo de su mismo clúster para mostrar el salón real con luces y música, aumentar el tiempo de permanencia en página (*dwell time*) y acelerar la confianza para reservar.

### 6.4 Métricas del Flywheel y Puente Operativo

Para validar que WordPress aporta negocio real (y no solo visitas vanidosas), el reporte semanal monitorea:
- Sesiones orgánicas locales hacia artículos de `clubspinning.online`.
- Clics en enlaces de retorno desde Stories/Facebook hacia artículos (`utm_source=instagram|facebook`).
- **Tasa de conversión página → clic reserva/WhatsApp** (`utm_source=blog`, meta `>= 4%–6%`).
- **Show-up Rate %** en recepción de alumnos que mencionan o llegan con el parámetro `utm_source=blog`.

**Referencias cruzadas del proyecto:**
- Estrategia diaria orgánica de Instagram, Facebook, GBP y embudos DM → `docs/01_plan_crecimiento_fb_ig.md`.
- Despliegue técnico completo en WHM/cPanel Neubox, REST API, Meta System User y CLI Windows → `docs/04_guia_configuracion_despliegue.md`.
- Mapeo 1:1 con plantillas `templates/wordpress/*`, `data/topic_backlog.json` y comandos `python -m automation.cli` → `docs/03_estrategia_automatizaciones_agente.md`.
