# Guía de Despliegue: `clubspinning.online` Estático en Cloudflare Pages vía GitHub (Opción A)

> **Arquitectura elegida:** **100% HTML estático SEO-first** en **Cloudflare Pages** (Free Tier) desplegado automáticamente desde **GitHub**, sirviendo tu landing principal (`https://clubspinning.online/`) y el blog orgánico en subcarpeta (`https://clubspinning.online/blog/`) sin WordPress, sin PHP, sin base de datos y sin sobrecargar tu hosting reseller de Neubox.

---

## 1. Por qué esta arquitectura reemplaza a WordPress en `clubspinning.online`

- **Velocidad y Core Web Vitals:** Cloudflare Pages entrega HTML estático comprimido con **Brotli + HTTP/3** desde su CDN global (`< 50–80 ms` TTFB), eliminando la lentitud de PHP/MySQL de WordPress en hosting compartido.
- **SEO Local consolidado al 100%:** Al publicar los artículos cada 2–3 días en `clubspinning.online/blog/<slug>/` (y no en un subdominio separado), toda la autoridad de enlaces e intención local (*"spinning Cumbres"*, *"Plaza Kune"*, *"primera clase spinning"*) fortalece directamente tu dominio principal y tu Google Business Profile.
- **Free Tier con holgura:** Cloudflare Pages Free incluye **hasta 100 proyectos**, **ancho de banda y visitas estáticas ilimitados**, **100 dominios personalizados con SSL gratis** y **500 builds/mes** (1 artículo cada 2–3 días consume solo ~10–15 deploys/mes, menos del 3%).
- **Mejoras SEO ya aplicadas sobre tu landing real de Club Spinning Cumbres:**
  - Extracción del logo Base64 a `site/logo-club-spinning.jpg` (HTML más ligero y cacheable 1 año).
  - `<link rel="canonical">`, **Open Graph** (`og:title`, `og:description`, `og:image`), **Twitter Card** y **JSON-LD `ExerciseGym`** (Plaza Kune, Local 208-A, Cumbres, Monterrey, N.L., coordenadas `25.7646903, -100.4123466`).
  - Enlace directo a `/blog/` en barra de navegación y pie de página.
  - Generación automática de `site/robots.txt`, `site/sitemap.xml` y `site/_headers` (seguridad + caché edge).

---

## 2. Estructura de la Carpeta Publicable (`site/`)

Cloudflare Pages publicará directamente el contenido de la carpeta **`site/`** (sin necesidad de Node.js ni paso de compilación en Cloudflare):

```text
site/
├── index.html                    # Landing principal de Club Spinning Cumbres (con SEO + JSON-LD + enlace /blog/)
├── privacidad.html               # Aviso de privacidad (con canonical)
├── terminos.html                 # Términos y condiciones (con canonical)
├── logo-club-spinning.jpg        # Logo extraído y cacheable
├── Clase_Spinning.jpeg           # Fotos reales del estudio en Plaza Kune
├── ClubSpinning_Foto1.jpg        # También usada como og:image por defecto
├── Spinning_Mensajes.jpeg
├── Entrada.jpeg
├── PlazaKune.jpeg
├── robots.txt                    # Directivas de rastreo + URL de sitemap.xml
├── sitemap.xml                   # Regenerado automáticamente en cada artículo
├── _headers                      # Cabeceras HTTP de seguridad y caché edge de Cloudflare Pages
└── blog/
    ├── index.html                # Índice del blog con filtro por clúster SEO
    ├── posts_manifest.json       # Manifiesto idempotente de artículos publicados
    ├── assets/
    │   └── <slug>.svg            # Infografías vectoriales ligeras
    └── <slug>/
        └── index.html            # Artículo HTML ultraligero con JSON-LD (BlogPosting + FAQPage + ExerciseGym)
```

---

## 3. Paso a Paso: Subir a GitHub y Conectar Cloudflare Pages

### Paso 1 — Crear repositorio privado o público en GitHub y subir el proyecto
Desde PowerShell en `c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico`:

```powershell
# 1. Validar antes de subir (verifica cero secretos y sintaxis)
python -m automation.cli validate --config-dir config --strict-secrets

# 2. Inicializar repositorio Git (si aún no existe)
git init
git branch -M main
git add .
git commit -m "feat: landing Club Spinning Cumbres + blog estático SEO para Cloudflare Pages"

# 3. Conectar con tu repositorio de GitHub y hacer push
git remote add origin https://github.com/TU_USUARIO/clubspinning-online.git
git push -u origin main
```

### Paso 2 — Crear el proyecto en Cloudflare Pages
1. Entra a **Cloudflare Dashboard → Workers & Pages → Create → Pages → Connect to Git**.
2. Selecciona tu repositorio `clubspinning-online`.
3. Configura exactamente estos 3 campos de build:
   - **Production branch:** `main`
   - **Framework preset:** `None`
   - **Build command:** *(déjalo completamente vacío)*
   - **Build output directory:** `site`
4. Pulsa **Save and Deploy**. En ~5–10 segundos tendrás una vista previa funcionando en `https://clubspinning-online.pages.dev/` y `https://clubspinning-online.pages.dev/blog/`.

### Paso 3 — Conectar `clubspinning.online` SIN perder tus correos de Neubox
1. Antes de cambiar DNS, abre **cPanel en Neubox → Zone Editor → `clubspinning.online`** y anota tus registros de correo actuales:
   - Registro **`MX`** (ej. `mail.clubspinning.online`, prioridad `0`)
   - Registro **`A`** de `mail` (ej. `207.210.228.84`)
   - Registros **`TXT`** de **SPF** (`v=spf1 ...`), **DKIM** (`default._domainkey`) y **DMARC** (`_dmarc`).
2. Agrega el dominio `clubspinning.online` en **Cloudflare Dashboard → Add a site (Plan Free)**. Cloudflare importará automáticamente tus registros DNS existentes; **verifica que el registro `A` de `mail` esté en modo *DNS only* (nube gris, sin proxy)** y que los registros `MX`, `SPF` y `DKIM` queden idénticos.
3. Cambia los 2 Nameservers de `clubspinning.online` en tu registrador de dominio por los que te asigna Cloudflare.
4. Una vez activo el dominio en Cloudflare, ve a **Workers & Pages → tu proyecto → Custom domains → Set up a custom domain**:
   - Agrega **`clubspinning.online`** (Cloudflare crea el CNAME raíz + SSL automático).
   - Opcional: agrega **`www.clubspinning.online`** y crea una *Redirect Rule* `301` de `www.clubspinning.online/*` → `https://clubspinning.online/$1`.

### Paso 4 — Enviar Sitemap a Google Search Console
1. Abre **Google Search Console** y verifica la propiedad de dominio `clubspinning.online` (con Cloudflare se verifica en 1 clic por registro DNS TXT).
2. Ve a **Sitemaps** y envía: `https://clubspinning.online/sitemap.xml`.
3. Usa **Inspección de URLs** sobre `https://clubspinning.online/` y `https://clubspinning.online/blog/` para solicitar la primera indexación inmediata.

---

## 4. Flujo Automático Diario / Cada 2–3 Días del Agente

### Comandos principales
```powershell
# 1. Regenerar o agregar artículos al blog estático en site/
python -m automation.cli build-site --site-dir site --topics 3 --date 2026-12-03

# 2. Probar en modo simulación local (7 días: artículos cada 2-3 días en HTML + IG + FB + KPI)
python -m automation.cli simulate --start-date 2026-12-03 --days 7 --web-target pages --out-dir outbox_sim

# 3. Ciclo diario en modo simulación (--dry-run): genera artículo HTML (si toca hoy) + paquetes IG/FB
python -m automation.cli run-cycle --date 2026-12-03 --web-target pages --site-dir site --dry-run

# 4. Publicar artículo del día en site/ y subir automáticamente a GitHub -> Cloudflare Pages (--live)
#    (Requiere ALLOW_LIVE_PUBLISH=true en .env o variable de entorno)
python -m automation.cli publish-pages --date 2026-12-03 --site-dir site --live
```

### Cómo automatizarlo en Windows (Programador de Tareas)
- Crea una tarea diaria a las **07:15 AM** (hora de Monterrey) ejecutando:
  - Programa: `python`
  - Argumentos: `-m automation.cli run-cycle --web-target pages --site-dir site --include-kpi --dry-run` (cambia `--dry-run` por `--live` una vez probado y con `ALLOW_LIVE_PUBLISH=true` en tu `.env` local).
  - Directorio de inicio: `c:\Users\lenovo\OneDrive\IA\Antigravity\Mkt Organico`
- Cada lunes, miércoles y viernes el agente generará un nuevo artículo HTML en `site/blog/<slug>/index.html`, actualizará `site/blog/index.html` y `site/sitemap.xml`, hará `git commit` + `git push` a `main` y **Cloudflare Pages** publicará los cambios en vivo en menos de 10 segundos.
