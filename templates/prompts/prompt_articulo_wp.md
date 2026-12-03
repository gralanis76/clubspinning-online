# Prompt Editorial WordPress (Cadencia cada 2–3 días) — {{run_date}}

Redacta y estructura el artículo de WordPress para **{{studio_nombre}}** (`{{studio_colonia}}, {{studio_ciudad}}`) dirigido a personas locales interesadas en iniciar o sostener el hábito presencial de spinning.

## Parámetros de entrada
- **ID y Slug:** `{{topic_id}}` / `{{topic_slug}}`
- **Clúster editorial:** {{topic_cluster_nombre}}
- **Título H1 objetivo:** {{topic_titulo}}
- **Palabra clave principal:** {{topic_keyword_principal}}
- **Palabras clave secundarias:** {{topic_keywords_secundarias}}
- **URL destino y estado inicial:** {{wp_base_url}} (`status={{wp_default_status}}`)
- **CTA de reserva con UTM:** {{utm_wp_url}}

## Requisitos de salida
1. Estructura clara con H2, párrafos breves accionables, 3 preguntas frecuentes (FAQ) y un bloque final con la oferta de primera clase: *{{studio_oferta_prueba}}*.
2. Si el artículo incluye infografía, genera el archivo SVG ligero y sube solo imágenes optimizadas; si incluye video, inserta enlace/embed externo (nunca subas MP4 pesados al hosting reseller Neubox).
3. Mantén el estado en `draft` hasta completar la revisión humana editorial.
