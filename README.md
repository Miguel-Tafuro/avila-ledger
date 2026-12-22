# 🏔️ Ávila Ledger (`avila-ledger`)

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-3.4-38B2AC?logo=tailwind-css&logoColor=white)](https://tailwindcss.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker_Compose-Containerized-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)

> **Plataforma PWA *Mobile-First* de Tesorería Capital-First, Tasas BCV/USDT, Inventario por Sabores, Facturero WhatsApp y Control de Fiados**, inspirada en la arquitectura de doble partida de **ZendroxTech** y diseñada para operar en `app.migueltafuro.com`.

---

## 📌 Resumen Ejecutivo

**Ávila Ledger** resuelve la contabilidad diaria de un negocio doméstico multimoneda en Venezuela (venta de helados, jugos, refrescos y hielo), separando estrictamente **Capital de Trabajo vs. Ganancia Neta** en USD BCV mientras concilia **1:1 en Bolívares exactos** con la cuenta bancaria real.

### Capacidades Clave (v1)

1. **💼 Tesorería Capital-First y Donut Chart:**
   * Gráfico circular interactivo con **Capital vs. Ganancia** en **USD (tasa BCV)** y equivalentes en **Bolívares (Bs.)**, **Euros (€)** y **USDT**.
   * **Invarianza 1:1 en Bolívares:** Los saldos de `Banco Bs. (Pago Móvil)` y `Efectivo Bs.` permanecen exactos; ante cambios diarios de tasa BCV solo se recalcula su poder adquisitivo en divisas, protegiendo el Capital primero.
   * **6 Movimientos Contables:** Inyección de Capital, Retiro de Capital, Reinversión (`Ganancia → Capital`), Retiro de Ganancias, Gasto Operativo y Transferencia entre Billeteras (`Bs. ↔ USD`).
2. **💱 Motor de Tasas BCV & USDT:**
   * Consulta oficial de `bcv.org.ve` (capturando USD, EUR y la `Fecha Valor` del lunes durante fines de semana), respaldo con `ve.dolarapi.com`, referencia **USDT** vía Binance P2P y ajuste manual.
3. **🧾 Facturero POS & Conciliación Exacta:**
   * Permite registrar el monto exacto recibido (sobrepagos como `2.000 Bs.` por `1.852 Bs.` o redondeos como `1.970 Bs.` por `1.975 Bs.`), ajustando automáticamente la Ganancia sin permitir ganancias negativas sobre el Capital.
   * Múltiples perfiles de **Pago Móvil** seleccionables por factura, con botones de **Copiar** y **Compartir por WhatsApp**.
4. **📒 Cuentas Acumuladas de Vecinos ("Fiados"):**
   * Descuenta stock físico al instante de entregar el producto y consolida consumos de distintos días en una sola cuenta abierta anclada en **USD**, convertida a **Bs.** a la tasa BCV del día en que el vecino paga.
5. **🍦 Inventario por Sabores & Publicidad Automática WhatsApp:**
   * Variantes con emojis agrupadas por presentación/precio fijo (`Paletas artesanales rellenas`, `Torta helada`, `Bolsa de Hielo` con costo `0.00`, `Refrescos`, `Jugos`).
   * Excluye automáticamente los sabores agotados (`stock = 0`) al generar el mensaje promocional de WhatsApp.
6. **🔐 Autenticación Privada por Magic Link + Código PWA:**
   * Acceso sin contraseñas mediante tokens criptográficos SHA-256 de un solo uso, código de 6 dígitos para PWA instalada en teléfono, envío por **Resend API** o **SMTP (465/587)**, cookies `HttpOnly; Secure` JWT y CLI operativa (`python -m app.cli check | test-email`). Ver guía completa en [docs/DEPLOY_PRODUCCION.md](docs/DEPLOY_PRODUCCION.md).

---

## 🏗️ Arquitectura del Sistema

```mermaid
flowchart TD
    Mobile["Teléfono / Navegador PWA (app.migueltafuro.com)"] -->|HTTPS| Nginx["Nginx Reverse Proxy (:8080)"]

    subgraph Docker Network
        Nginx -->|Static React PWA| Web["Frontend React 18 + Tailwind"]
        Nginx -->|/api/*| API["FastAPI Backend (Python 3.11)"]
        API -->|SQLAlchemy 2.0| DB[("PostgreSQL 16 (Numeric Precision)")]
    end

    API -->|Async httpx| BCV["BCV Oficial + DolarApi + Binance P2P USDT"]
    API -->|SMTP / Local Link| Auth["Magic Link Auth (JWT HttpOnly)"]
```

---

## 🚀 Despliegue Rápido con Docker

### 1. Configurar variables de entorno
```bash
cp .env.example .env
# Edita .env con tu ADMIN_EMAIL, NEGOCIO_WHATSAPP y datos reales de Pago Móvil
```

### 2. Levantar servicios y verificar pruebas
```bash
docker compose up -d --build
docker compose exec -T backend pytest -v
```

### 3. Acceso local
* **Web App PWA:** `http://localhost:8080`
* **API Healthcheck:** `http://localhost:8080/api/health`
* **Documentación Swagger:** `http://localhost:8080/docs`

---

## 🔒 Privacidad y Portafolio

* Todo dato sensible (`ADMIN_EMAIL`, teléfono WhatsApp real, credenciales SMTP, cuentas de Pago Móvil y respaldos SQL) está excluido del control de versiones mediante `.gitignore`.

---

## 👤 Autor

**Miguel Tafuro** — *Full-Stack Developer & DevOps Builder*
* **GitHub:** [@Miguel-Tafuro](https://github.com/Miguel-Tafuro)
* **Web:** `https://migueltafuro.com`
