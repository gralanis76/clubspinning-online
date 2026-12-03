# Plan Maestro de Crecimiento Orgánico en Facebook e Instagram — Club Spinning (Estudio Físico Presencial)

> **Propósito del documento:** Estrategia operativa integral y lista para producción (Requerimiento R1 / Feature F1) enfocada en atraer público local en un radio de **3 a 5 km** hacia un **estudio físico presencial de spinning**, maximizar las señales orgánicas de descubrimiento de Meta (*Sends per Reach*, *Saves per Reach*, *Watch Time* y SEO local) y convertir la atención digital en **reservas presenciales sobre bicicleta** sin depender de pauta pagada.
>
> **Integración con el ecosistema del proyecto:**
> - **Configuración externa:** Todos los datos de identidad, horarios, ubicación, WhatsApp y palabras clave de este plan se parametrizan en `config/studio.example.json` y `config/cadence.json`.
> - **Plantillas ejecutables:** Los guiones y formatos se corresponden con `templates/instagram/` (`reel_script.md`, `carousel_slides.md`, `stories_diarias.md`, `caption_local.md`) y `templates/facebook/` (`post_comunidad_local.md`, `evento_rodada.md`, `post_articulo_blog.md`).
> - **Ecosistema web y automatización:** Sincronizado con la estrategia editorial de `clubspinning.online` (`docs/02_evaluacion_estrategia_wordpress_neubox.md`), la arquitectura de automatización (`docs/03_estrategia_automatizaciones_agente.md`) y el despliegue técnico (`docs/04_guia_configuracion_despliegue.md`).

---

## Perfil de Referencia Configurable (`config/studio.example.json`)

Para que este plan sea ejecutable de inmediato sin textos genéricos incompletos, todos los guiones, copys y embudos utilizan un **perfil de referencia realista de estudio físico presencial**. Al desplegar en tu estudio real, únicamente sustituye los valores en `config/studio.example.json` (sin reescribir la lógica estratégica ni las plantillas):

| Clave en `config/studio.example.json` | Valor de referencia listo para producción | Nota operativa |
|---|---|---|
| `nombre` / `marca_corta` | `Club Spinning Studio` / `Club Spinning` | Nombre comercial visible en bio, Name Field y Google Business Profile (NAP consistente). |
| `ciudad` / `colonia` | `Ciudad de México` / `Del Valle` | Ciudad y colonia primaria (`zona_influencia`: Del Valle, Narvarte y Nápoles, radio 3–5 km). |
| `direccion` | `Av. División del Norte 1420, Col. Del Valle, Benito Juárez, C.P. 03100, Ciudad de México` | Dirección física verificable (`referencia_ubicacion`: a 2 cuadras de Metro División del Norte; estacionamiento para bicicletas y autos). |
| `horarios.resumen` | `Lun–Vie 06:00–20:45 h \| Sáb 07:30–11:15 h \| Dom 08:30–10:45 h` | Turnos reales: L–V `06:00, 07:00, 08:30, 18:00, 19:00 y 20:00 h`; Sáb `07:30, 09:00 y 10:30 h`; Dom `08:30 y 10:00 h`. Capacidad: `24` bicis. |
| `url_reservas` | `https://clubspinning.online/clase-prueba` | Landing dedicada a la primera clase muestra con botón de reserva y mapa. |
| `whatsapp_e164` | `+525500000000` | **Número ficticio de ejemplo**; sustitúyelo por tu línea comercial real en `config/studio.example.json` y `.env`. |
| `palabras_clave_dm` | `PRUEBA`, `HORARIOS`, `BICI` | Disparadores exactos en comentarios y mensajes directos (DM) con respuestas base configuradas. |
| `hashtags_locales` | `["#SpinningCDMX", "#IndoorCyclingCDMX", "#SpinningDelValle", "#RodadaPresencial", "#ClubSpinning", "#CardioCDMX", "#FitnessDelValle", "#CiclismoIndoor"]` | Banco de 8 etiquetas locales del estudio (de donde cada post toma 3–5 combinaciones como mínimo editorial, o 5–10 según `config/cadence.json`). |
| `utm_defaults` | `utm_medium=organic` (`wp_source=wordpress`, `ig_source=instagram`, `fb_source=facebook`, prefijo `clubspinning`) | Parámetros estándar para medir qué red y publicación generan reservas reales. |

---

## 1. Posicionamiento Hiperlocal y Optimización de Perfiles (IG + FB + GBP)

En un estudio físico de spinning, **las vistas de personas que viven a 40 km no llenan bicicletas**. La prioridad absoluta es construir densidad geográfica y relevancia local en un radio de **3 a 5 km** alrededor de `Av. División del Norte 1420, Col. Del Valle`, convirtiendo a Instagram, Facebook y Google Business Profile en un circuito único de captación presencial.

### 1.1 Segmentos de Público Local (Personas Objetivo)

1. **Principiante intimidado ("Quiero hacer cardio sin lastimarme ni sentirme fuera de lugar"):**
   - **Barrera principal:** Miedo a no aguantar los 45 minutos, no saber ajustar la bicicleta o no tener tenis de ciclismo.
   - **Qué lo convence:** Ver instructores explicando el ajuste en 30 segundos, saber que cada quien regula su resistencia, luz tenue en el salón y préstamo de calzado o tenis cómodos.
2. **Profesional urbano de la zona (25 a 42 años, vive o trabaja a menos de 15 minutos):**
   - **Barrera principal:** Falta de tiempo entre traslados y jornada laboral; busca eficiencia y logística resuelta.
   - **Qué lo convence:** Sesiones puntuales de 45 minutos en horarios antes (06:00–08:30) o después de oficina (18:00–20:00), regaderas, lockers, estacionamiento/bicicletero y reserva en menos de 2 minutos por WhatsApp.
3. **Dupla o grupo social de fin de semana ("Busco un plan activo con amigos o pareja"):**
   - **Barrera principal:** Pereza de ir solo al gimnasio el sábado o domingo por la mañana.
   - **Qué lo convence:** Rodadas temáticas musicales (rock, pop 90s, reggaetón, electrónica), mecánica *"Invita a tu dupla"* para apartar dos bicis juntas y café post-rodada en la colonia.

### 1.2 Optimización de Cuenta Profesional de Instagram

Configura la cuenta como **Profesional (Empresa o Creador)** y vincúlala de forma obligatoria a la Página de Facebook dentro de **Meta Business Portfolio** (requisito técnico indispensable para publicar vía Instagram Graph API).

- **Nombre visible (Name Field — máximo 30 caracteres, indexado por el buscador de IG y Google):**
  - Fórmula: `<nombre> | <colonia>` (<= 30 caracteres)
  - Configuración lista: `Club Spinning | Del Valle`
- **Usuario (Handle):** `@clubspinning.online`
- **Categoría visible:** `Estudio de ciclismo indoor` (o `Gimnasio / Centro de fitness`).
- **Biografía optimizada (<=150 caracteres, orientada a visita física):**
  ```text
  Indoor cycling 45 min · Principiantes
  📍 Col. Del Valle · Calas y regaderas
  ⏰ L-V 6–20:45 | S 7:30–11:15 | D 8:30–10:45
  👇 DM "PRUEBA" o agenda:
  ```
- **Enlace principal en Bio con UTM:**
  `https://clubspinning.online/clase-prueba/?utm_source=instagram&utm_medium=bio&utm_campaign=perfil_permanente`
- **Botones de Acción en Perfil:** Activar botón **Cómo llegar** (coordenadas exactas del estudio) y botón **WhatsApp** (`+525500000000` de ejemplo).
- **5 Historias Destacadas (Highlights) permanentes:**
  1. `Primera Clase`: qué esperar al llegar, cómo ajustamos tu bici 15 minutos antes, qué ropa traer y CTA directo a DM `PRUEBA`.
  2. `Horarios`: tabla clara de turnos matutinos, vespertinos y fin de semana + instrucción para apartar bici.
  3. `Ubicación`: clip de 15 segundos caminando desde la avenida principal, entrada exacta del local, estacionamiento y bicicletero.
  4. `Instructores`: ficha humana de cada coach (género musical favorito, estilo de clase y horarios que imparte).
  5. `Resultados`: testimonios reales de alumnos de la zona, celebraciones de 25, 50 y 100 rodadas y reseñas presenciales.

### 1.3 Optimización de Página de Facebook

- **Vinculación técnica:** Conectar la Página de Facebook con `@clubspinning.online` en **Meta Business Portfolio** (`Configuración del negocio > Cuentas > Cuentas de Instagram`).
- **Pestaña Información completa (coherencia NAP):** Mismo nombre (`Club Spinning`), dirección exacta con pin verificado en el mapa, horario de recepción, rango de precios y URL `https://clubspinning.online`.
- **Botón principal de la Página:** Configurar **Enviar mensaje de WhatsApp** o **Reservar** apuntando a `https://clubspinning.online/clase-prueba/?utm_source=facebook&utm_medium=page_cta&utm_campaign=perfil_permanente`.
- **Publicación fijada en el muro:** Tarjeta de bienvenida *"¿Primera vez en bici? Ven a rodar 45 minutos en Col. Del Valle"* con fotografía real del salón iluminado, lista breve de turnos disponibles y llamado directo a comentar `PRUEBA` o escribir por WhatsApp.

### 1.4 Sinergia con Google Business Profile (GBP)

Las redes sociales despiertan el deseo; Google Maps captura a quien busca *"spinning cerca de mí"* listo para reservar hoy:

- **Categoría principal:** `Centro de ciclismo indoor` o `Gimnasio`; categoría secundaria: `Club deportivo`.
- **Cadencia semanal en GBP:**
  1. Subir **3 fotografías reales de clase o del salón** cada semana (reutilizando las mejores tomas reales publicadas en IG/FB).
  2. Publicar **1 Novedad/Evento semanal** en GBP replicando la rodada temática creada en Facebook Events.
  3. Responder el **100% de las reseñas en menos de 48 horas** integrando lenguaje local natural (por ejemplo: *"¡Gracias por venir a tu clase de spinning en Col. Del Valle, te esperamos en tu próxima rodada!"*).
- **Puente físico a reseñas:** Código QR en recepción para invitar a alumnos felices a dejar su reseña en Google Maps al completar su tercera clase.

### 1.5 Señales Locales Obligatorias en Cada Publicación

1. **Geotag obligatorio:** Alternar en todas las publicaciones entre el punto exacto del estudio (`Club Spinning`) y puntos de referencia reales a menos de 1.5 km (parques, avenidas principales, estaciones de transporte o plazas de la colonia) para posicionarse en búsquedas por mapa en Instagram.
2. **SEO en las primeras 2 líneas del caption:** Incluir palabras clave de búsqueda local natural (`clases de spinning en Col. Del Valle`, `estudio de indoor cycling en CDMX`, `cardio sin impacto para principiantes`).
3. **Estrategia de Hashtags (piso editorial 3–5, alineado con `config/cadence.json`):** Aunque la API de Instagram permite hasta **30 hashtags**, este plan establece un piso editorial de **3 a 5 hashtags hiperlocales y de nicho** por publicación (2 geográficos + 2 de disciplina + 1 de marca), alineado con `config/cadence.json` (**5 recomendados** por pieza automatizada, rango `5–10`, siempre `<= 30` límite API) para evitar señales de spam y mejorar la clasificación temática.

---

## 2. Estrategia de Descubrimiento Local y Alianzas (Radio 3–5 km)

### 2.1 Alianzas mediante Instagram Collabs (Radio 3–5 km)

La función **IG Collab** publica un mismo Reel o Carousel simultáneamente en el perfil del estudio y en el perfil del negocio aliado, duplicando la exposición orgánica entre vecinos de la misma zona sin invertir en anuncios y disparando los reenvíos por DM (*Sends per Reach*).

- **Cadencia:** **2 publicaciones IG Collab al mes** (una cada quincena), siempre grabadas en locación real con un incentivo físico rastreable por código.
- **5 perfiles aliados prioritarios en la zona:**
  1. **Cafeterías de especialidad y barras de smoothies (a menos de 10 minutos caminando):** Reel conjunto *"Tu combo de sábado en Col. Del Valle: 45 minutos en Club Spinning + café frío con 15% presentando tu reserva del día"* (código `COFFEE15`).
  2. **Clínicas de fisioterapia, quiropraxia o nutrición deportiva:** Reel educativo *"3 ajustes en la bicicleta de spinning para proteger tus rodillas y espalda baja"* + pase doble de evaluación/clase (`FISIO2X1`).
  3. **Clubes de corredores (running), senderismo o canchas de pádel locales:** Reel/Carousel *"Cross-training sin impacto para corredores: sustituye un día de asfalto por una rodada controlada"*.
  4. **Coworkings y oficinas corporativas del corredor cercano:** Paquete *"After-Office sobre bici los viernes a las 19:00"* con enlace UTM corporativo para equipos de trabajo.
  5. **Tiendas locales de ropa deportiva o comunidades universitarias cercanas:** Retos de fin de mes con pase doble presencial para estudiantes o clientes de la tienda.

### 2.2 Estrategia en Grupos Vecinales y Eventos de Facebook

Facebook mantiene una enorme tracción hiperlocal gracias a las comunidades de colonia y la agenda de eventos presenciales:

- **Grupos locales (vecinos de la colonia, corredores de parques cercanos, padres de familia y comunidades de bienestar):**
  - **Regla estricta anti-spam:** Prohibido publicar volantes comerciales diarios o listas frías de precios. Primero se aporta valor útil (por ejemplo, enlace a una guía de postura de `clubspinning.online` o invitación a una rodada abierta de fin de semana respetando las normas de los administradores).
  - **Formato efectivo:** Publicación en primera persona con tono vecinal + foto real del salón con alumnos + pregunta abierta a la comunidad + invitación a comentar `PRUEBA` o escribir por WhatsApp.
- **Facebook Events (Eventos presenciales semanales o quincenales):**
  - Crear **1 evento público cada 1 o 2 semanas** (ej. *"Rodada Open House para Principiantes — Sábado 10:30 h"* o *"Rodada Temática Rock vs Pop 90s"*).
  - Cuando un vecino marca *"Me interesa"* o *"Asistiré"*, Facebook notifica orgánicamente a sus contactos cercanos geográficamente.
  - Configurar siempre: imagen de portada limpia `1200×628 px` (JPEG `<8 MB`), dirección física exacta, límite real de lugares (*"Solo 24 bicis disponibles"*) y enlace de registro UTM en el campo de entradas (`https://clubspinning.online/clase-prueba/?utm_source=facebook&utm_medium=event&utm_campaign=open_house_sabado`).

### 2.3 Mecánica de Referidos Presencial + Digital: `"Invita a tu Dupla"` (`Pase Doble`)

Diseñada específicamente para maximizar **Sends per Reach** (la señal orgánica más potente en Instagram para alcanzar a no-seguidores):

- **Activación digital (martes y jueves):** Publicar Reels cortos y Stories diseñados para reenviarse por DM o WhatsApp con el mensaje *"Mándaselo a la persona con la que siempre dices 'el lunes empezamos'"*.
- **Incentivo físico simétrico en el estudio:** El alumno actual invita a una persona nueva de su círculo local; el invitado toma su primera clase a tarifa preferencial de primera vez (o pase doble) y, en cuanto ambos hacen *check-in* presencial en recepción, el alumno anfitrión recibe **1 crédito de clase adicional o bebida hidratante de cortesía**.

### 2.4 Tres Puentes Físicos con Códigos QR dentro del Estudio

1. **QR 1 — Zona de espejo / salida del salón:** *"Sube tu historia después de rodar, etiqueta a `@clubspinning.online` y participa cada domingo por 1 pase doble para invitar a tu dupla"*. Genera prueba social orgánica frente a amigos que viven o trabajan en la misma zona.
2. **QR 2 — Recepción / barra de hidratación:** *"¿Ya completaste tus primeras 3 rodadas? Cuéntale a otros vecinos en Google Maps en 30 segundos"*. Impulsa el posicionamiento local en GBP.
3. **QR 3 — Vestidores y tarjeta física de bienvenida:** *"¿Vienes este sábado con un amigo? Escanea aquí y aparten 2 bicis juntas por WhatsApp"*. Abre chat prellenado con `utm_source=studio_qr&utm_medium=offline`.

---

## 3. Cinco Pilares de Contenido, Cadencia Semanal y Límites Técnicos Meta

### 3.1 Los 5 Pilares de Contenido

| # | Pilar | % del mix | Objetivo algorítmico primario | Ejemplo de enfoque | CTA presencial |
|---|---|---|---|---|---|
| 1 | **Energía y Comunidad de Estudio** | 30% | *Sends per Reach* y *Watch Time* | Luces del salón, drops musicales, rodadas temáticas, ambiente de grupo real | `"Mándaselo a tu dupla y comenten BICI"` |
| 2 | **Técnica y Cero Miedo (Principiantes)** | 25% | *Saves per Reach* | Ajuste de asiento/manubrio en 30s, resistencia sin dolor de rodillas, tenis normales vs. calas | `"Guárdalo para tu 1.ª rodada y escribe PRUEBA"` |
| 3 | **Ciencia, Salud y Resultados Reales** | 20% | *Saves* + Tráfico cualificado a `clubspinning.online` | Cardio sin impacto, VO2 max, reducción de estrés post-oficina, hidratación | `"Lee la guía completa y agenda tu clase muestra"` |
| 4 | **Instructores y Detrás de Cámaras** | 15% | Confianza y retención de seguidores | Cómo arma su playlist un coach, preparación 10 min antes de abrir, perfil humano | `"Ven a conocer la clase de las 19:00"` |
| 5 | **Prueba Social y Retos Locales** | 10% | Conversión directa a DM y reserva | Hitos de 25/50/100 clases de vecinos, testimonios de 15s, Open House del sábado | `"Aparta tu bici para este sábado con HORARIOS"` |

### 3.2 Cadencia Semanal Operativa de 7 Días (Sincronizada con WordPress y `config/cadence.json`)

Los artículos de `clubspinning.online` se publican cada **2 a 3 días** (**Lunes, Miércoles y Viernes** a las `07:30 h` según `config/cadence.json`), y cada uno alimenta directamente las piezas sociales de la semana (`Stories` diarias `06:45 h`, `Feed IG` `12:30 h`, `Facebook Page` `13:00 h` y `weekly-report` los domingos a las `20:00 h`):

| Día | Pilar | Instagram (Feed + Stories) | Facebook (Página + Comunidad) | Sincronía WordPress (`docs/02`) | Señal y Objetivo |
|---|---|---|---|---|---|
| **Lunes** | Pilar 2 (Técnica) | **Carousel 7–8 slides** (derivado del artículo WP del lunes) + **Stories 4 frames** (turnos de la semana + encuesta) | **Post con enlace Open Graph UTM** al artículo WP + Reel educativo reciclado | **Publicación Artículo WP #1** (`principiantes-tecnica`) | *Saves per Reach* + tráfico SEO local |
| **Martes** | Pilar 1 (Energía / Dupla) | **Reel 15–20s** con gancho `<3s` (*"POV: entras a tu primera clase de 7pm"*) + **Stories 4 frames** | **Reel nativo sin marca de agua** + recordatorio en Evento del sábado | Atomización de clips reales del estudio | *Sends per Reach* (reenvíos a duplas) |
| **Miércoles** | Pilar 3 (Salud / Ciencia) | **Caption local (`instagram/caption_local.md` en `config/cadence.json`) + Reel educativo 25–35s o Carousel infográfico** (JPEG derivado de infografía WP) + **Stories FAQ en vivo** | **Post de artículo WP (`facebook/post_articulo_blog.md`)** + publicación conversacional en Grupos locales con enlace UTM al blog | **Publicación Artículo WP #2** (`salud-rendimiento`) | *Saves* + consultas DM `HORARIOS` |
| **Jueves** | Pilar 4 (Instructores / Backstage) | **Reel 15–30s** de coach/playlist + **Stories** (caja de preguntas + cupos restantes de viernes) | **Foto/Reel humano de instructor** + invitación abierta en Evento FB (`facebook/evento_rodada.md`) | Enlace en Story hacia guía relacionada | Confianza + *DM Inquiries* |
| **Viernes** | Pilar 5 (Prueba Social / Finde) | **Carousel 7 slides** (resumen de artículo WP + testimonios locales) + **Stories** de ambiente y cupos sábado/domingo | **Post de artículo WP** con tarjeta Open Graph + último llamado al Evento del sábado | **Publicación Artículo WP #3** (`guia-local-comunidad` o `musica-mindset-retos`) | *Booked First Rides* para sábado y domingo |
| **Sábado** | Pilar 1 + 5 (Comunidad en Vivo) | **Reel corto 10–15s** grabado en la rodada de la mañana + **Stories 4–5 frames** reposteando etiquetas UGC de asistentes | **Evento semanal (`facebook/evento_rodada.md` en `config/cadence.json`) + álbum/crónica de rodada con foto real de grupo** + check-in de ubicación local | Recolección de preguntas reales de alumnos nuevos | *Sends*, *UGC local* y *Show-up* |
| **Domingo** | Pilar 2 / Planificación Semanal | **Stories 4 frames** (horarios de la nueva semana + encuesta de turno favorito + sticker DM `PRUEBA`) | **Post comunitario ligero** abriendo reservas de lunes a miércoles + revisión de KPIs | Ejecución de `weekly-report` y selección de temas de objeciones DM para WP | Llenar bicis de lunes a miércoles |

### 3.3 Reglas Técnicas Obligatorias de Plataforma (Meta Graph API `v25.0`)

Tanto el equipo humano como la automatización (`automation/validators.py` y `automation/publishers.py`) deben cumplir sin excepción estos límites verificados de Meta Graph API:

| Parámetro técnico | Instagram Graph API (`v25.0`) | Facebook Pages Graph API (`v25.0`) | Regla operativa de este plan |
|---|---|---|---|
| **Formato de imagen (`image_url`)** | **Únicamente JPEG** (`<= 8 MB`), relación `4:5` (`1080×1350`) a `1.91:1`, sRGB, URL HTTPS pública (nunca PNG/WebP/SVG). | JPEG/PNG `< 8 MB`; tarjetas Open Graph `1200×630 px`. | Alojar JPEGs exportados en `https://clubspinning.online/wp-content/uploads/...` con acceso abierto a `facebookexternalhit/1.1`. |
| **Carruseles (`CAROUSEL`)** | **Máximo 10 slides** por publicación (límite estricto de API aunque la app móvil permita 20). | Álbumes o enlaces múltiples con Page Access Token. | Diseñar todos los carruseles entre **6 y 8 slides** (siempre `<= 10`). |
| **Reels (`REELS`)** | MP4/MOV H.264/HEVC + audio AAC `<= 48 kHz`, átomo `moov` al inicio, `9:16` (`1080×1920`), **sin marcas de agua** de TikTok/CapCut. | Video nativo / Reels Page API (`publish_video`). | Duración óptima **15–35 s** (tope editorial `<= 90 s` para máxima retención). |
| **Longitud de Caption** | Máximo API **2,200 caracteres**. | Hasta varios miles de caracteres (óptimo corto escaneable). | Mantener captions entre **350 y 900 caracteres** para evitar truncamiento y facilitar lectura rápida. |
| **Hashtags y Menciones** | Máximo API **30 hashtags** y **20 `@mentions`**. | Opcional (0–3 hashtags). | Usar **3 a 5 hashtags hiperlocales** como piso editorial (**5 recomendados** por pieza automatizada en `config/cadence.json`, rango `5–10`, siempre `<= 30` límite API) y 1–2 en FB. |
| **Texto alternativo (`alt_text`)** | Máximo **1,000 caracteres**, soportado **solo en imágenes individuales y slides de carrusel**. | Metadatos de imagen / Open Graph. | **Nunca enviar `alt_text` en Reels ni en Stories** (la API rechaza el parámetro). |
| **Programación nativa** | **NO existe programación nativa en IG Graph API** (contenedores expiran a las 24 h). | **SÍ permite programación nativa** (`published=false` + `scheduled_publish_time` en UNIX seconds entre **10 min y 30 días** adelante) con Page Access Token. | Para IG, el agente (`cadence_engine.py`) publica en tiempo real en la ventana diaria; en FB puede programar o publicar directo. |
| **Stories (`STORIES`)** | Efímeras 24 h, sin `caption` ni `alt_text` por API. | Page Stories con Page Token. | Stickers interactivos (encuesta, pregunta, enlace UTM) los coloca el staff manualmente tras publicar el frame base. |

---

## 4. Embudos de Conversión DM-por-Palabra-Clave a Bici Presencial

Enviar a un prospecto frío directamente a un *"link en la bio"* sin contexto reduce la conversión móvil. Este plan reemplaza la fricción por un **embudo conversacional en 5 pasos** basado en las tres palabras clave definidas en `config/studio.example.json`: **`PRUEBA`**, **`HORARIOS`** y **`BICI`**.

1. **Paso 1 — Disparador en Comentario o DM:**
   - Cada Reel, Carousel, Story y Post de Facebook termina solicitando escribir una palabra clave exacta:
     - **`PRUEBA`**: Para personas nuevas que buscan su primera clase muestra presencial o pase doble.
     - **`HORARIOS`**: Para quien ya decidió probar y necesita revisar turnos disponibles mañana/tarde/fin de semana.
     - **`BICI`**: Para dudas técnicas rápidas de principiante (calzado, ajuste, nivel) o apartar lugar en una rodada temática.
2. **Paso 2 — Respuesta Inicial (< 5 minutos):**
   - Automatizable mediante respuestas rápidas de Meta Business Suite / ManyChat o respuesta manual de recepción en un clic. Entrega la información prometida inmediatamente y hace **máximo 2 preguntas de calificación**.
3. **Paso 3 — Calificación Rápida (3 variables operativas):**
   - *Experiencia:* ¿Es tu primera vez en spinning o ya has rodado antes?
   - *Ventana horaria:* ¿Prefieres turno matutino (`06:00–08:30`), vespertino (`18:00–20:00`) o fin de semana (`Sáb 07:30–11:15 / Dom 08:30–10:45`)?
   - *Acompañamiento:* ¿Vienes solo/a o apartamos 2 bicis juntas para tu dupla?
4. **Paso 4 — Cierre hacia Reserva Presencial / WhatsApp con UTM:**
   - Enviar el enlace directo de reserva (`https://clubspinning.online/clase-prueba/?utm_source=instagram&utm_medium=dm_keyword&utm_campaign=prueba_primera_vez`) o enlace directo de WhatsApp (`https://wa.me/525500000000?text=Hola%2C%20vengo%20de%20Instagram%20(palabra%20PRUEBA)%20y%20quiero%20apartar%20mi%20bici`), confirmando **día, hora y número de bici asignada**.
5. **Paso 5 — Protocolo Anti-No-Show y Checklist Previo a la Primera Clase:**
   - Para lograr una asistencia real (**Show-up Rate >= 75%**), toda reserva confirmada recibe un recordatorio **24 horas antes (T-24h)** y otro **3 horas antes (T-3h)** por WhatsApp con el pin exacto de Google Maps y este micro-checklist:
     - Llegar **15 minutos antes** para registro en recepción y ajuste personalizado de asiento y manubrio con el instructor.
     - Traer tenis cómodos de suela firme (o indicar tu talla al reservar si deseas préstamo de calzado con calas SPD), botella de agua de 750 ml–1 L y ropa deportiva transpirable.
     - Regla de oro para primer ingreso: **tú controlas la perilla de resistencia de tu bicicleta en todo momento**; puedes bajar el ritmo o hidratarte cuando lo necesites.

---

## 5. Cinco Guiones y Plantillas Completas de Ejemplo en Español (Listos para Usar)

Los siguientes cinco entregables están redactados listos para copiar, grabar o programar. Los valores de marca, dirección, URL y teléfono corresponden al perfil de referencia editable en `config/studio.example.json` y se alinean con `templates/instagram/*` y `templates/facebook/*`.

### 5.1 Ejemplo 1 — Reel Completo (`templates/instagram/reel_script.md` + `caption_local.md`)

- **Pilar:** Pilar 2 — Técnica y Cero Miedo para Principiantes.
- **Formato técnico:** Video vertical `9:16` (`1080×1920 px`), MP4 H.264 + AAC `48 kHz`, duración exacta **24 segundos**, sin marcas de agua, portada JPEG `1080×1350 px`. *(Nota API: no enviar parámetro `alt_text` en `media_type=REELS`.)*
- **Guion segundo a segundo:**
  - **00–03 s (Gancho visual + texto grande en pantalla):** Coach sonriendo junto a una bicicleta en el salón con luz cálida. Texto en pantalla: *"¿Miedo a tu 1.ª clase de spinning? Esto pasa los primeros 15 min 👇"*. Voz/audio: *"Si nunca has entrado a un salón de spinning por miedo a no aguantar, mira esto."*
  - **03–09 s (Escena 1 — Llegada):** Toma rápida entrando a recepción (`Club Spinning`), recibiendo botella/toalla y ajustando altura del asiento a la cadera con un coach. Texto: *"1. Llegas 15 min antes y ajustamos TU bici contigo"*.
  - **09–15 s (Escena 2 — Primeros pedaleos):** Toma de pies pedaleando con tenis normales y mano girando la perilla de resistencia. Texto: *"2. Tú mandas en tu resistencia (cero presión)"*.
  - **15–19 s (Escena 3 — Ambiente):** Plano abierto con luces bajas del salón, música energética y grupo pedaleando sincronizado sin competir. Texto: *"3. Luces bajas, buena música y a tu ritmo"*.
  - **19–24 s (Cierre + CTA presencial):** Coach frente a cámara en el salón. Texto: *"Comenta PRUEBA y aparta tu bici en Col. Del Valle"*. Voz: *"Te esperamos en Av. División del Norte 1420. Comenta PRUEBA y te mando los horarios de hoy."*
- **Caption completo listo para publicar (722 caracteres — dentro del óptimo <=900 y límite <=2,200):**
  ```text
  ¿Quieres empezar clases de spinning en Col. Del Valle pero te da nervio tu primera vez? 🚴‍♂️✨

  En Club Spinning no necesitas condición previa ni zapatos especiales. Llegas 15 minutos antes, ajustamos tu bicicleta según tu estatura y durante los 45 minutos tú decides cuánta resistencia poner.

  Estamos en Av. División del Norte 1420, Col. Del Valle (a dos cuadras de Metro División del Norte), con turnos desde las 6:00 AM y hasta las 20:00 h (cierre 8:45 PM).

  👇 Comenta "PRUEBA" o envíanos un DM con esa palabra para recibir los horarios disponibles y reservar tu primera rodada presencial.

  📍 Geotag: Club Spinning — Col. Del Valle, CDMX
  #SpinningDelValle #IndoorCyclingCDMX #RodadaLocal #ClubSpinning #CardioSinImpacto
  ```

### 5.2 Ejemplo 2 — Carousel Completo de 8 Slides (`templates/instagram/carousel_slides.md`)

- **Pilar:** Pilar 2 y 3 — Técnica + Salud (diseñado para maximizar *Saves per Reach* y *Sends per Reach*).
- **Formato técnico:** **8 slides exactos** (cumpliendo el límite estricto de `<= 10` items de IG Graph API), imágenes **JPEG `1080×1350 px` (`4:5`)**, `< 2 MB` c/u, alojadas en `https://clubspinning.online/wp-content/uploads/...`.
- **Contenido y `alt_text` por slide (todos `<= 180` caracteres, muy por debajo del tope API de `1,000`):**
  1. **Slide 1 (Portada gancho):** Titular: *"7 cosas que ojalá me hubieran dicho antes de mi 1.ª clase de spinning"* | Subtítulo: *"Guía rápida para rodar sin miedo en Col. Del Valle"* | Visual: Foto real del salón con iluminación cálida y bicicleta en primer plano.
     - `alt_text`: `Bicicleta de spinning iluminada en el salón presencial de Club Spinning Col. Del Valle con título guía para primera clase.`
  2. **Slide 2:** Titular: *"1. No necesitas tener condición física previa"* | Texto: *"La bicicleta se adapta a tu ritmo desde el día uno; todos empezamos en resistencia suave."* | Visual: Alumna principiante sonriendo en calentamiento.
     - `alt_text`: `Alumna principiante sonriendo durante el calentamiento sentado sobre bicicleta estática de spinning.`
  3. **Slide 3:** Titular: *"2. El ajuste a la cadera evita dolor de rodillas"* | Texto: *"Al pararte junto al asiento, debe quedar a la altura de tu hueso de la cadera. Llega 15 min antes y lo ajustamos contigo."* | Visual: Coach señalando la altura correcta del asiento respecto a la cadera.
     - `alt_text`: `Instructor ajustando la altura del asiento a nivel de la cadera antes de iniciar la clase de indoor cycling.`
  4. **Slide 4:** Titular: *"3. Puedes venir con tus tenis normales"* | Texto: *"Nuestras bicis tienen canastilla para tenis deportivos de suela firme y sistema SPD si prefieres préstamo de calas."* | Visual: Primer plano del pedal doble (canastilla + cala).
     - `alt_text`: `Primer plano de pedal dual de bicicleta de spinning compatible con tenis deportivos normales y calzado SPD.`
  5. **Slide 5:** Titular: *"4. Tú controlas la perilla de resistencia"* | Texto: *"Nadie ve ni juzga tu nivel. Si necesitas sentarte, bajar carga o tomar agua, el salón está contigo."* | Visual: Mano girando perilla roja/negra de resistencia.
     - `alt_text`: `Mano ajustando la perilla manual de resistencia de la bicicleta durante una rodada guiada.`
  6. **Slide 6:** Titular: *"5. Las luces bajas eliminan la pena"* | Texto: *"En cuanto empieza la música, cada quien se concentra en su respiración y en el ritmo del grupo."* | Visual: Toma amplia del salón con luces ambientales tenues y grupo rodando.
     - `alt_text`: `Vista general de clase grupal de spinning con luces ambientales tenues y ritmo musical.`
  7. **Slide 7:** Titular: *"6. En 45 minutos sales con la mente despejada"* | Texto: *"Es cardio sin impacto articular ideal para liberar el estrés después de trabajar."* | Visual: Alumnos saliendo hidratados y sonrientes en recepción.
     - `alt_text`: `Asistentes hidratándose y sonriendo en recepción al terminar una sesión de 45 minutos de spinning.`
  8. **Slide 8 (Cierre CTA):** Titular: *"7. Ven acompañado/a: Invita a tu dupla"* | Texto: *"Guarda este post para tu primera rodada y envíaselo a quien va a rodar contigo en Club Spinning (Av. División del Norte 1420)."* | Visual: Dos bicicletas juntas con tarjeta *"Reserva tu 1.ª rodada"*.
     - `alt_text`: `Dos bicicletas de spinning juntas con invitación para reservar primera clase presencial en Col. Del Valle.`
- **Caption completo del Carousel (650 caracteres — dentro del óptimo <=900 y límite <=2,200):**
  ```text
  ¿Llevas semanas queriendo probar clases de spinning en Col. Del Valle pero algo te detiene? Guarda esta guía de 7 puntos antes de tu primera rodada. 📌

  En Club Spinning recibimos principiantes todos los días: llegas 15 minutos antes, ajustamos tu bicicleta, te explicamos cómo funciona la resistencia y ruedas 45 minutos a tu propio paso en Av. División del Norte 1420, Col. Del Valle.

  👉 Reenvíale este carrusel a la persona con la que quieres venir y comenta "PRUEBA" para enviarte los horarios disponibles de esta semana.

  📍 Geotag: Col. Del Valle, Ciudad de México
  #SpinningDelValle #IndoorCyclingCDMX #RodadaLocal #ClubSpinning #CardioSinImpacto
  ```

### 5.3 Ejemplo 3 — Secuencia de Stories Diarias de 4 Frames (`templates/instagram/stories_diarias.md`)

*(Nota técnica: Si los fondos de imagen/video se suben vía `media_type=STORIES`, el staff agrega manualmente los stickers interactivos desde la app móvil de Instagram inmediatamente después de publicarse, ya que la API no soporta stickers interactivos ni `caption`/`alt_text`.)*

- **Frame 1 (Contexto físico y escasez real — 08:30 h):**
  - *Visual:* Foto vertical real del salón recién preparado con bicicletas alineadas.
  - *Texto en pantalla:* *"Martes de buena energía en Col. Del Valle ⚡ Hoy quedan 4 bicis libres a las 18:00 y 3 bicis a las 19:00"*.
  - *Sticker manual:* Sticker de Ubicación `Club Spinning`.
- **Frame 2 (Interacción de algoritmo — 11:00 h):**
  - *Visual:* Clip de 6 segundos del instructor preparando la playlist de la tarde.
  - *Texto en pantalla:* *"¿Cuál horario te acomoda mejor para cerrar el día rodando?"*
  - *Sticker manual:* **Encuesta**: Opción A `"Team 18:00 h"` | Opción B `"Team 19:00 h"`.
- **Frame 3 (Prueba social y eliminación de miedo — 14:00 h):**
  - *Visual:* Foto de alumna real después de su clase matutina con su botella de agua.
  - *Texto en pantalla:* *"Sofía llegó hace 3 semanas sin haber hecho cardio en un año. Hoy completó su clase 10 sin dolor de rodillas 🙌"*.
- **Frame 4 (Conversión directa a bici — 16:00 h):**
  - *Visual:* Tarjeta limpia con mapa pequeño y botón visual *"Tu primera clase hoy o mañana"*.
  - *Texto en pantalla:* *"¿Quieres apartar una de las bicis de hoy o venir mañana 7:00 AM? Toca el enlace o responde PRUEBA aquí abajo 👇"*.
  - *Sticker manual:* **Sticker de Enlace** hacia `https://clubspinning.online/clase-prueba/?utm_source=instagram&utm_medium=story&utm_campaign=cupos_diarios`.

### 5.4 Ejemplo 4 — Post de Grupo Local de Facebook + Evento de Facebook (`templates/facebook/post_comunidad_local.md` & `evento_rodada.md`)

#### Parte A: Publicación en Grupo Vecinal o de Corredores de Facebook

```text
¡Hola vecinos de la Del Valle! 👋 Quería compartirles por si alguien anda buscando una opción de cardio cerca de casa que no castigue las rodillas.

En Club Spinning (sobre Av. División del Norte 1420, a dos cuadras de Metro División del Norte) abrimos lugares de primera vez para este sábado a las 10:30 h pensado 100% para principiantes: llegamos 15 minutos antes para ajustar tu bicicleta a tu estatura, usamos música variada (rock y pop) y cada quien maneja su propia resistencia sin presiones.

Si te gustaría probar solo/a o armar plan con algún amigo o pareja del rumbo, puedes ver qué llevar y apartar tu bici aquí:
https://clubspinning.online/clase-prueba/?utm_source=facebook&utm_medium=group_post&utm_campaign=open_house_sabado

Si tienen dudas sobre horarios de entre semana (tenemos turnos de 06:00 a 08:30 h y de 18:00 a 20:00 h, cierre 20:45 h) o estacionamiento, déjenme un comentario y con gusto les paso los detalles. ¡Nos vemos rodando! 🚴‍♂️
```
*(Acompañar con 1 fotografía real del salón con luz natural y alumnos sonriendo, nunca volante genérico de texto.)*

#### Parte B: Evento Público de Facebook (`Rodada Open House Principiantes`)

- **Título del evento:** `Rodada Open House para Principiantes — Club Spinning Col. Del Valle`
- **Fecha y hora:** `Sábado 10:30 h – 11:15 h`
- **Ubicación física:** `Club Spinning Studio — Av. División del Norte 1420, Col. Del Valle, Benito Juárez, C.P. 03100, Ciudad de México`
- **Imagen de portada:** Archivo JPEG `1200×628 px` (`< 2 MB`) alojado en `clubspinning.online` con foto real del estudio y texto breve legible.
- **URL de registro / entradas:** `https://clubspinning.online/clase-prueba/?utm_source=facebook&utm_medium=event&utm_campaign=open_house_principiantes`
- **Descripción completa del evento:**
  ```text
  ¿Quieres probar el indoor cycling sin presiones y cerca de casa? Te invitamos a nuestra Rodada Open House presencial pensada especialmente para quienes vienen por primera vez o buscan retomar el ejercicio sin impacto en articulaciones.

  📋 Itinerario del sábado:
  • 10:15 h — Recepción, bienvenida y ajuste personalizado de tu bicicleta (asiento y manubrio).
  • 10:30 h a 11:15 h — Rodada guiada de 45 minutos (nivel principiante-intermedio; tú controlas tu resistencia).
  • 11:15 h a 11:30 h — Estiramiento final, hidratación y foto opcional de cierre.

  🚲 Mecánica "Invita a tu dupla": Si traes a un acompañante por primera vez, pueden apartar dos bicicletas juntas y recibir bebida hidratante al hacer check-in en recepción.

  ⚠️ Cupo real limitado a 24 bicicletas por sesión.
  Aparta tu lugar en línea: https://clubspinning.online/clase-prueba/?utm_source=facebook&utm_medium=event&utm_campaign=open_house_principiantes
  O escríbenos por WhatsApp al +525500000000 (ejemplo configurable) indicando "PRUEBA SÁBADO".
  ```
- **Nota técnica de programación en Facebook Pages Graph API:** Las publicaciones promocionales o recordatorios del evento hacia la Página de Facebook admiten programación nativa mediante `Page Access Token` usando `published=false` y `scheduled_publish_time` en segundos UNIX entre **10 minutos y 30 días** hacia el futuro.

### 5.5 Ejemplo 5 — Secuencia Completa de Mensajes Directos (DM) por Palabra Clave

#### Flujo A — Palabra clave `PRUEBA`
- **Respuesta automática/inmediata (< 5 min):**
  ```text
  ¡Qué gusto saludarte! 🚴‍♂️✨ Qué padre que quieras venir a rodar a Club Spinning Studio (Av. División del Norte 1420, Col. Del Valle).

  Para recomendarte el mejor turno y apartar tu bici sin costo de inscripción, cuéntame rápido:
  1. ¿Es tu primera vez en spinning o ya has tomado clases antes?
  2. ¿Te queda mejor en la mañana (06:00–08:30), en la tarde-noche (18:00–20:00) o el fin de semana?
  ```
- **Respuesta tras calificación y cierre a reserva:**
  ```text
  ¡Perfecto! Te recomiendo muchísimo nuestro turno de las 19:00 h entre semana (o el de las 10:30 h del sábado), es súper amigable para arrancar a tu ritmo y llegamos 15 min antes para ajustar tu bicicleta contigo.

  Aparta tu bici directamente aquí:
  👉 https://clubspinning.online/clase-prueba/?utm_source=instagram&utm_medium=dm_keyword&utm_campaign=prueba_primera_vez

  Si prefieres que te la aparte yo de una vez o vienes con tu dupla para apartar 2 bicis juntas, dime qué día quieres venir y tu nombre completo (o mándanos WhatsApp directo: https://wa.me/525500000000?text=Hola%2C%20vengo%20de%20Instagram%20(PRUEBA)%20y%20quiero%20apartar%20mi%20bici).
  ```

#### Flujo B — Palabra clave `HORARIOS`
```text
¡Hola! Aquí tienes los horarios presenciales vigentes en Club Spinning (Col. Del Valle):

🌅 Lunes a Viernes — Mañana: 06:00, 07:00 y 08:30 h
🌇 Lunes a Viernes — Tarde/Noche: 18:00, 19:00 y 20:00 h
☀️ Sábado: 07:30, 09:00 y 10:30 h | Domingo: 08:30 y 10:00 h

¿Qué día y horario te gustaría venir esta semana para revisar lugares libres y apartar tu bici? Si es tu primera clase, aquí tienes el enlace directo de pase prueba: https://clubspinning.online/clase-prueba/?utm_source=instagram&utm_medium=dm_keyword&utm_campaign=horarios
```

#### Flujo C — Palabra clave `BICI`
```text
¡Hola! 🚲 Sobre nuestras bicicletas y clases presenciales en Col. Del Valle:
• Ajustamos asiento y manubrio a tu estatura 15 min antes de iniciar.
• No necesitas zapatos especiales: puedes usar tus tenis deportivos normales (y también contamos con sistema SPD si usas calas).
• Cada clase dura 45 minutos y tú regulas tu propia resistencia.

¿Te gustaría que revisemos disponibilidad para venir hoy o este fin de semana? Puedes reservar aquí: https://clubspinning.online/clase-prueba/?utm_source=instagram&utm_medium=dm_keyword&utm_campaign=bici
```

#### Manejo de las 3 Objeciones Más Frecuentes en DM
1. ***"No tengo nada de condición física, me da pena no aguantar":***
   ```text
   Es lo más normal del mundo y justo para eso está pensada tu primera clase 🙌. En el salón las luces son bajas, nadie compite contigo y tú controlas la perilla de resistencia. Si necesitas pedalear suave o sentarte a tomar agua durante la sesión, está perfecto. En 3 clases notas cómo cambia tu aire.
   ```
2. ***"¿Necesito comprar zapatos especiales de ciclismo?"***
   ```text
   Para nada 👟. Nuestras bicicletas tienen pedal doble: de un lado tienen canastilla para tus tenis deportivos normales (de preferencia con suela firme) y del otro lado clip SPD por si más adelante quieres usar zapatos de ciclismo o pedir nuestro préstamo en recepción.
   ```
3. ***"¿Cuánto cuesta después de la clase prueba?"***
   ```text
   Tu primera rodada la puedes tomar con pase muestra preferencial para que pruebes el salón, la música y al coach sin compromiso. Después manejamos paquetes flexibles de 4, 8 o 12 clases al mes y pase ilimitado (si te inscribes el día de tu primera clase aplicamos un beneficio especial de bienvenida). ¿Te aparto lugar para que la vivas primero?
   ```

#### Recordatorio Anti-No-Show (T-24h y T-3h) y Seguimiento Post-Clase (+2h)
- **T-24h (WhatsApp):**
  ```text
  ¡Hola! Mañana te esperamos en Club Spinning Studio para tu primera rodada a las 19:00 h en Av. División del Norte 1420, Col. Del Valle. Recuerda llegar 15 min antes para ajustar tu bici, traer tenis cómodos y botella de agua. Confírmame con un "LISTO" si seguimos confirmados 🙌.
  ```
- **T-3h (WhatsApp):**
  ```text
  ¡Hoy rodamos! 🚴‍♂️ Tu bicicleta ya está apartada para las 19:00 h. Aquí tienes nuestra ubicación directa en mapa: https://clubspinning.online/clase-prueba/#ubicacion. Llega 15 min antes y pregunta en recepción por el ajuste de bienvenida.
  ```
- **Post-primera clase (+2h después):**
  ```text
  ¡Felicidades por completar tu primera rodada en Club Spinning! 🔥 ¿Cómo sentiste el ajuste de la bici y la música? Si te gustó la experiencia, durante las próximas 48 horas tienes activo tu paquete de bienvenida y puedes traer a una dupla a su primera rodada. ¡Nos vemos de nuevo en la bici!
  ```

---

## 6. Tablero de KPIs Semanales, Metas y Guardrails (Qué NO Hacer)

### 6.1 Tablero Semanal de Desempeño y Conversión Presencial

Estos indicadores se consolidan cada domingo mediante `python -m automation.cli weekly-report` (alimentado con `data/sample_metrics.json` o la exportación real de la semana) y se cruzan con la **bitácora física de recepción**:

| KPI | Fórmula de cálculo | Fuente de datos | Meta Arranque (Mes 1) | Meta Tracción (Mes 2–3) | Acción correctiva si cae por debajo |
|---|---|---|---|---|---|
| **Sends per Reach (%)** | `(Envíos por DM / Alcance total) × 100` | IG Insights / Meta Business Suite | `>= 1.2%` | `>= 2.0%` | Reforzar Reels cortos de duplas (*"Envíaselo a..."*) y humor local identificable. |
| **Saves per Reach (%)** | `(Guardados / Alcance total) × 100` | IG Insights | `>= 1.5%` | `>= 2.5%` | Aumentar carruseles prácticos de ajuste de bici, postura y rutinas de hidratación. |
| **Retención en Reels** | `3-sec Hold %` y `% Watch Time promedio` | IG Reels Insights | `>= 35%` hold 3s / `>= 50%` retención | `>= 42%` hold 3s / `>= 60%` retención | Reescribir el gancho visual de los primeros 2 segundos con texto más directo al problema del principiante. |
| **DM Trial Inquiries** | Total de usuarios únicos que activan `PRUEBA`, `HORARIOS`, `BICI` o WhatsApp | Meta Inbox + WhatsApp Business | `15 – 25 / semana` | `35 – 60 / semana` | Simplificar el CTA final (pedir 1 sola palabra clave) y activar Story con encuesta + enlace directo. |
| **Booked First Rides** | Reservas confirmadas con día, hora y número de bici | Bitácora recepción / Sistema de reservas | `10 – 18 / semana` | `25 – 40 / semana` | Revisar velocidad de respuesta en DM (<5 min) y reducir preguntas de calificación a máximo 2. |
| **Show-up Rate (%)** | `(Asistentes físicos reales / Reservas confirmadas) × 100` | Bitácora física de recepción | `>= 70%` | `>= 75% – 82%` | Auditar envío puntual de recordatorios T-24h y T-3h con pin de ubicación y horario de llegada 15 min antes. |
| **Retención 14 días (%)** | `(Nuevos que toman 2.ª clase o paquete en 14d / Asistentes 1.ª clase) × 100` | Bitácora física / Caja | `>= 35%` | `>= 40% – 50%` | Ajustar onboarding presencial del coach en primeros 15 min y enviar mensaje de seguimiento +2h post-clase. |
| **WP Orgánico → WhatsApp/Reserva** | `(Clics botón reserva o WhatsApp desde blog / Sesiones desde social/Google) × 100` | `clubspinning.online` (UTMs) | `>= 3.5%` | `>= 5.0%` | Mover caja CTA de primera clase más arriba en los artículos y reforzar mensajes prellenados de WhatsApp. |

*(Nota de referencia con `data/sample_metrics.json`: las metas de tracción de Mes 2–3 —`>= 2.0%` Sends/Reach y `>= 2.5%` Saves/Reach— representan el piso mínimo operativo; `data/sample_metrics.json` fija sus `objetivos_referencia` en `2.5%` Sends/Reach y `3.5%` Saves/Reach, e ilustra una semana saludable con razones reales calculadas de **`3.46%` Sends/Reach** (`168 / 4,850`) y **`4.43%` Saves/Reach** (`215 / 4,850`).)*

### 6.2 Ritual Operativo Dominical

Cada domingo a las **20:00 horas** (en línea con `config/cadence.json`):
1. Ejecutar el reporte automatizado desde la raíz del proyecto:
   ```cmd
   python -m automation.cli weekly-report --metrics data/sample_metrics.json --date 2026-11-24 --out-dir outbox --dry-run
   ```
   *(Sustituyendo `data/sample_metrics.json` por el archivo actualizado de métricas semanales cuando esté en operación real.)*
2. Cruzar los resultados digitales con la bitácora física de recepción (nombre del visitante, palabra clave o UTM de origen, asistencia confirmada, si trajo dupla y si compró paquete).
3. Anotar las **3 preguntas u objeciones más repetidas de la semana** en DMs y enviarlas a `data/topic_backlog.json` para que el motor editorial de `clubspinning.online` responda esas dudas la semana siguiente.

### 6.3 Guardrails — Lista Roja Operativa (Qué NO Hacer)

1. **NO comprar seguidores, likes ni participar en grupos de intercambio ("pods"):** Destruye el porcentaje *Sends per Reach*, llena la cuenta de perfiles fuera de la ciudad que jamás pisarán el estudio y frena el alcance orgánico local.
2. **NO subir Reels con marcas de agua de TikTok o CapCut:** Meta reduce la distribución de videos reciclados con logotipos externos visibles.
3. **NO usar únicamente plantillas genéricas de Canva sin rostros ni bicis reales:** Quien busca un estudio presencial necesita ver la iluminación real del salón, la limpieza, las bicicletas y la energía del coach antes de atreverse a reservar.
4. **NO hacer spam en Grupos de Facebook con volantes diarios de precios:** Provoca expulsión inmediata de los administradores y limita la reputación de la cuenta.
5. **NO usar "Link en la bio" como único llamado a la acción:** Genera abandono en móvil; alternar siempre entre palabra clave en DM (`PRUEBA` / `HORARIOS` / `BICI`) y stickers de enlace en Stories.
6. **NO hacer promesas médicas ni de pérdida de peso milagrosa** (*"baja 8 kilos en 15 días"*): Viola las políticas de salud de Meta y destruye la credibilidad del estudio. Comunicar beneficios reales: energía, resistencia cardiovascular, salud mental, bajo impacto articular y constancia.
7. **NO publicar vía Graph API sin validar límites de plataforma:** Nunca enviar carruseles de más de 10 slides, nunca pasar archivos PNG/SVG/WebP a `image_url` en Instagram, nunca enviar `alt_text` en Reels o Stories, y nunca intentar programar nativamente publicaciones de Instagram vía API (`scheduled_publish_time` aplica exclusivamente a Facebook Pages).
8. **NO dejar una reserva confirmada sin recordatorios T-24h y T-3h:** Sin confirmación ni indicaciones claras de llegada y estacionamiento, la tasa de inasistencia de primera vez supera el 45%.
