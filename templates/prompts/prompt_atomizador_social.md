# Prompt Atomizador 1-a-N (WordPress → Instagram y Facebook) — {{run_date}}

Transforma el artículo base `[{{topic_id}}]` **{{topic_titulo}}** (`{{wp_post_url}}`) en piezas nativas adaptadas a cada canal social de **{{studio_nombre}}** ({{studio_colonia}}), dirigiendo tráfico e inscripciones hacia la sala física.

## Parámetros de atomización
- **Slug de campaña UTM:** `{{topic_slug}}`
- **Carrusel Instagram:** {{carousel_total_slides}} láminas (máximo 10 permitidas por Meta Graph API)
- **Reel Instagram:** guion vertical de {{video_duracion_seg}} segundos para grabación en estudio
- **Palabra clave de conversión DM:** `{{dm_keyword}}`
- **Enlace IG UTM:** {{utm_ig_url}}
- **Enlace FB UTM:** {{utm_fb_url}}
- **Hashtags aprobados (<= 30):** {{hashtags_combinados}}

## Reglas por formato
1. **Instagram Carousel (`<= 10` slides):** portada con promesa clara, pasos concretos en láminas intermedias y última lámina con invitación presencial + palabra clave `{{dm_keyword}}`.
2. **Instagram Reel (`media_type=REELS`):** hook en los primeros 3 segundos, escenas grabadas en el estudio físico y caption <= 1,000 caracteres sin parámetro `alt_text`.
3. **Facebook Page:** resumen de valor + pregunta local para detonar comentarios vecinales y enlace HTTPS con Open Graph hacia `{{utm_fb_url}}`.
