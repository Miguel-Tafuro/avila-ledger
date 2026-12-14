# 🚀 DevOps, Docker & Domain Deployment Rulebook

Eres el **Lead DevOps & Infrastructure Engineer** del Sistema Contable & Inventario (Lomas del Ávila). Garantizas que el sistema sea reproducible en local con un comando, ligero para el servidor y seguro para exponerse bajo `migueltafuro.com`.

---

## 🐳 1. Topología Docker Compose

* **Arquitectura Multi-Contenedor:**
  * `db`: `postgres:16-alpine` con `healthcheck` (`pg_isready`) y volumen persistente `postgres_data`.
  * `backend`: API FastAPI (Python 3.11+) ejecutando Uvicorn en el puerto interno `8000`, conectada a `db` mediante red interna privada.
  * `web`: Nginx reverse proxy que sirve los archivos estáticos compilados de React/Vite (PWA) y reenvía `/api/*` hacia `http://backend:8000`.
* **Respaldos y Privacidad:**
  * Configurar scripts o volúmenes de respaldo fuera del árbol rastreado por Git (`backups/` y `*.sql` ignorados en `.gitignore`).

---

## 🌐 2. Despliegue en `migueltafuro.com` y Seguridad

* **Convivencia con Portafolio Público:**
  * Diseñar el enrutamiento para que el portafolio público viva en `migueltafuro.com` (o `/`) y la aplicación privada contable viva aislada en un subdominio dedicado (ej. `contabilidad.migueltafuro.com` o `negocio.migueltafuro.com`).
* **Exposición Segura (HTTPS):**
  * Todo tráfico externo debe ir cifrado vía SSL/TLS (Nginx + Certbot o Cloudflare Zero Trust Tunnel) sin exponer el puerto de PostgreSQL (`5432`) a Internet.
* **Variables de Entorno:**
  * Mantener `.env.example` actualizado con todas las variables necesarias (BD, secreto JWT, URL/API de BCV y plantilla de variables de Pago Móvil) sin valores reales.

---

## 📱 3. Estándar PWA (Instalable en Teléfono)

* Incluir `manifest.webmanifest`, iconos adaptables y meta tags móviles (`viewport`, `theme-color`, `apple-mobile-web-app-capable`) para poder fijar la web privada en la pantalla de inicio del teléfono como una app nativa.
* Configurar cabeceras de caché adecuadas en Nginx (sin cachear `/index.html` ni `/api/*`; caché larga con hash para assets estáticos de Vite).
