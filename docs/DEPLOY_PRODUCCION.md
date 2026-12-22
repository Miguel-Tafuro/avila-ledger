# 🚀 Guía de Despliegue a Producción y Magic Link (`app.migueltafuro.com`)

Esta guía te deja **Ávila Ledger** funcionando en tu servidor con dominio propio (`https://app.migueltafuro.com`), **HTTPS obligatorio** y **Magic Link + código de 6 dígitos para PWA** por correo real en menos de 10 minutos.

---

## 1. Preparar `.env` en el servidor

Copia la plantilla y edita tus valores privados (este archivo está en `.gitignore` y **nunca** se sube a GitHub):

```bash
cp .env.example .env
```

### 1.1 Generar una clave JWT segura
```bash
docker compose exec backend python -m app.cli generate-secret
```
Pega el resultado en `JWT_SECRET_KEY=...` dentro de `.env`.

### 1.2 Variables mínimas de producción en `.env`
```env
APP_ENV=production
APP_PORT=8090
APP_BASE_URL=https://app.migueltafuro.com

POSTGRES_USER=avila_user
POSTGRES_PASSWORD=UNA_CLAVE_LARGA_Y_SEGURA
POSTGRES_DB=avila_ledger_db

JWT_SECRET_KEY=PEGA_AQUI_EL_RESULTADO_DE_GENERATE_SECRET
JWT_EXPIRE_DAYS=30
MAGIC_LINK_EXPIRE_MINUTES=15

# Puedes poner 1 correo o varios separados por coma
ADMIN_EMAIL=tu-correo@ejemplo.com
```

---

## 2. Configurar envío real del Magic Link (elige Opción A o Opción B)

Cada correo enviado incluye **dos formas de entrar** (válidas por 15 min y de un solo uso):
1. **Botón Magic Link (1 clic):** abre `https://app.migueltafuro.com/?token=...` e inicia sesión al instante.
2. **Código de 6 dígitos:** pensado para cuando abras **Ávila Ledger** instalada como **PWA** en la pantalla de inicio de tu teléfono y no quieras salir de la app.

### Opción A (Recomendada): **Resend API** (HTTPS puerto 443)
Ideal para servidores caseros y VPS porque viaja por HTTPS (`443`) y **ningún proveedor bloquea el puerto** (gratis hasta 3.000 correos/mes):

1. Crea una cuenta en [resend.com](https://resend.com).
2. En **Domains**, agrega `migueltafuro.com` y añade en tu DNS (Cloudflare / registrador) los registros **DKIM / SPF** que Resend te indica (toma ~2 minutos).
3. Crea una **API Key** con permiso *Sending access*.
4. Agrega esto a tu `.env`:
```env
EMAIL_PROVIDER=resend
RESEND_API_KEY=re_xxxxxxxxxxxxxxxxxxxx
EMAIL_FROM=Ávila Ledger <acceso@migueltafuro.com>
```
> **Tip para probar antes de verificar tu dominio:** si aún no verificas DNS, deja `EMAIL_FROM=` vacío; Resend usará `onboarding@resend.dev` y te permitirá enviar correos de prueba a tu propio correo de cuenta Resend.

### Opción B: **Gmail con Contraseña de Aplicación (SMTP)**
No requiere configurar DNS en tu dominio:

1. Activa la verificación en 2 pasos en tu cuenta de Google.
2. Crea una **Contraseña de Aplicación** en *Seguridad → Contraseñas de aplicaciones* (16 letras sin espacios).
3. Agrega esto a tu `.env`:
```env
EMAIL_PROVIDER=smtp
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_USER=tu-correo@gmail.com
SMTP_PASSWORD=tu_app_password_16_letras
EMAIL_FROM=Ávila Ledger <tu-correo@gmail.com>
SMTP_USE_TLS=false
```
*(También funciona en puerto `587` con `SMTP_USE_TLS=true`.)*

---

## 3. Conectar `https://app.migueltafuro.com` con HTTPS

En producción (`APP_ENV=production`), la cookie de sesión `avila_session` se emite con `HttpOnly; Secure; SameSite=Lax`, por lo que el navegador **exige HTTPS**.

### Opción 1: Cloudflare Tunnel (sin abrir puertos en tu router)
1. En Cloudflare Zero Trust → **Tunnels**, apunta el hostname público `app.migueltafuro.com` hacia `http://localhost:8090` (el puerto `APP_PORT` de `avila_web`).
2. Cloudflare gestiona el certificado TLS/HTTPS automáticamente y Nginx ya conserva `X-Forwarded-Proto: https`.

### Opción 2: Nginx en el host + Certbot (VPS con IP pública)
```nginx
server {
    server_name app.migueltafuro.com;

    location / {
        proxy_pass http://127.0.0.1:8090;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
Luego ejecuta `sudo certbot --nginx -d app.migueltafuro.com`.

---

## 4. Levantar y verificar con la CLI integrada

```bash
docker compose up -d --build
```

1. **Auditar configuración de producción:**
   ```bash
   docker compose exec backend python -m app.cli check
   ```
   Debe responder `Resultado: LISTO PARA PRODUCCIÓN`.
2. **Enviar un Magic Link real de prueba a tu correo:**
   ```bash
   docker compose exec backend python -m app.cli test-email
   ```
   Revisa tu correo (o spam la primera vez), haz clic en el botón **Entrar a Ávila Ledger** o escribe el código de 6 dígitos en la pantalla de login.
3. **Acceso de emergencia por SSH (si alguna vez falla tu proveedor de correo):**
   ```bash
   docker compose exec backend python -m app.cli magic-link
   ```

---

## 5. Migrar tu base de datos local actual al servidor (sin perder registros)

En tu PC actual (donde ya tienes inventario, vecinos y Libro Diario):
```bash
docker compose exec -T db pg_dump -U avila_user -d avila_ledger_db --clean --if-exists > avila_backup.sql
```
Copia `avila_backup.sql` de forma privada al servidor (por `scp`, **nunca** por Git) y restaura:
```bash
docker compose up -d db
docker compose exec -T db psql -U avila_user -d avila_ledger_db < avila_backup.sql
docker compose up -d --build
```
*(Borra `avila_backup.sql` después de confirmar que todo cargó correctamente.)*
