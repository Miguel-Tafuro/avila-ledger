# 🧠 Ávila Ledger (`avila-ledger`) — Master Agent Orchestrator & Governance

Bienvenido al entorno de desarrollo de **Ávila Ledger (`avila-ledger`)**. Esta plataforma web privada *mobile-first* (y pieza de portafolio profesional alojada en `app.migueltafuro.com` y GitHub) gestiona un negocio doméstico de venta de **hielo, jugos, helados y refrescos**, inspirándose en la arquitectura de tesorería de doble partida de **ZendroxTech**: segregación **Capital-First (Capital vs. Ganancia)**, tasas **BCV (USD, EUR y tasa del lunes en fines de semana)** + **USDT**, inventario por presentaciones y sabores con emojis, generador automático de publicidad para WhatsApp, facturero con múltiples perfiles de Pago Móvil, cuentas consolidadas de vecinos ("fiados"), conciliación bancaria manual 1:1 y autenticación por **Magic Link**.

---

## 🏛️ 1. Principios Operativos Globales

1. **Do No Harm / Nunca Romper Código Funcional:** No refactorizar ni eliminar código operativo existente sin permiso explícito y verificación automatizada.
2. **Separación Estricta de Dominios:** Respetar los límites entre capas: el Frontend (React/Tailwind) no realiza lógica contable crítica ni consultas directas a BD; el Backend (FastAPI) expone contratos tipados con Pydantic v2; la Base de Datos (PostgreSQL 16) evoluciona mediante migraciones explícitas e idempotentes.
3. **Cero Secretos ni Datos Personales en Git:** NUNCA incluir credenciales, tokens, contraseñas, correo o teléfono personal del dueño, datos reales de Pago Móvil (cédula, teléfono, banco real) ni nombres/teléfonos reales de vecinos en el código fuente o volcados SQL rastreados. Todo dato sensible vive en `.env` (ignorado por Git) o en la configuración de BD privada.
4. **Simplicidad Mobile-First:** Toda pantalla y flujo crítico (anotar venta, fiar a un vecino descontando stock al instante, registrar un cobro exacto, copiar sabores disponibles para WhatsApp) debe poder operarse con una sola mano desde el teléfono en pocos toques.
5. **Planificar Antes de Codificar:** Antes de crear o modificar código, redactar un plan técnico breve (2–3 puntos) indicando *qué* cambiará, *por qué* y *cómo* se evitarán regresiones.

---

## 👥 2. Roster de Agentes Especializados y Skills

Adopta las reglas o activa el skill del especialista que corresponda según la tarea:

* 🎨 **Frontend & Mobile UX Specialist (`.agents/rules/frontend.md`):** UI/UX *mobile-first*, gráfico donut/pastel de Capital vs. Ganancia (USD BCV + equivalentes Bs., EUR y USDT), botones de tesorería estilo ZendroxTech, inventario por sabores con emojis, facturero con selector de Pago Móvil y PWA.
* ⚙️ **Backend & API Architect (`.agents/rules/backend.md`):** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0 ORM, autenticación por **Magic Link** + cookie `HttpOnly` JWT, cliente asíncrono de tasas BCV (USD/EUR/lunes) + USDT y transacciones atómicas.
* 🗄️ **Database & Ledger DBA (`.agents/rules/database.md`):** PostgreSQL 16 (3FN), precisión `Numeric(14,2)` / `Numeric(14,4)`, las 3 billeteras reales (`Banco Bs.`, `Efectivo Bs.`, `Efectivo USD`), inventario por presentaciones/sabores, cuentas acumuladas de vecinos ("fiados") y libro diario con conciliación 1:1.
* 🚀 **DevOps & Deployment Specialist (`.agents/rules/devops.md`):** Docker Compose (`avila_db`, `avila_backend`, `avila_web`), Nginx reverse proxy, despliegue seguro en `app.migueltafuro.com`, HTTPS/Cloudflare Tunnel y configuración PWA.
* 🛡️ **QA, Financial & Security Auditor (`.agents/rules/qa-auditor.md`):** Revisión de diffs, invariantes contables (Capital-First, ganancia nunca negativa, invarianza 1:1 de Bs. ante devaluación, sobrepagos, redondeos), auditoría responsive móvil y control de secretos antes de cada commit.
* 💼 **Skill Contable & BCV (`.agents/skills/tesoreria-bcv-fiados/SKILL.md`):** Fórmulas exactas de segregación Capital-First, tasas BCV USD/EUR/lunes + USDT, abonos parciales, sobrepagos, redondeos y movimientos de tesorería.
* 💬 **Skill WhatsApp & Facturero (`.agents/skills/whatsapp-plantillas-facturero/SKILL.md`):** Plantillas con emojis de sabores disponibles por inventario, consolidación de facturas de vecinos y selector de Pago Móvil para copiar o compartir por WhatsApp.

---

## 📦 3. Protocolo de Git y Control de Versiones

Todos los agentes deben mantener un historial limpio y profesional apto para revisión de portafolio en GitHub (`avila-ledger`):

1. **Verificar Estado Antes de Modificar:** Ejecutar `git status` o revisar `git diff` antes y después de cada cambio.
2. **Conventional Commits:** Usar estrictamente el estándar [Conventional Commits](https://www.conventionalcommits.org/):
   * `feat: ...` para nuevas funcionalidades.
   * `fix: ...` para corrección de errores.
   * `docs: ...` para documentación y `README.md`.
   * `style: ...` para ajustes de CSS, diseño o formato visual.
   * `refactor: ...` para reordenar código sin cambiar comportamiento.
   * `test: ...` para pruebas automatizadas.
   * `chore: ...` para dependencias, Docker o configuración.
3. **Commits Atómicos:** Mantener commits pequeños y enfocados en un solo propósito.
4. **Reglas de Seguridad en Git:** Prohibido usar `git push --force` sobre `main`, prohibido modificar `.gitignore` para exponer `.env` o respaldos reales, y prohibido commitear dumps SQL con datos privados de clientes.

---

## 🗺️ 4. Mapa de Arquitectura (`avila-ledger`)

```text
├── backend/                  # API FastAPI (Python 3.11+)
│   ├── app/
│   │   ├── main.py           # Rutas REST, auth Magic Link y entrypoint
│   │   ├── config.py         # Configuración Pydantic BaseSettings desde .env
│   │   ├── models.py         # Modelos ORM SQLAlchemy (3FN + Libro Diario)
│   │   ├── schemas.py        # Esquemas Pydantic v2 (validación estricta)
│   │   ├── database.py       # Motor PostgreSQL y sesiones
│   │   ├── seed.py           # Semillas idempotentes (3 billeteras y catálogo base)
│   │   └── services/         # auth.py, rates.py (BCV/USDT), accounting.py, whatsapp.py
│   ├── tests/                # Pruebas automatizadas pytest
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/                 # Web App PWA Mobile-First (React 18 / Vite / Tailwind)
│   ├── src/
│   │   ├── components/       # LoginMagicLink, RatesHeader, Donut, Tesorería, POS, Fiados, Inventario
│   │   ├── api.js            # Cliente fetch con credenciales cookie
│   │   └── App.jsx           # Navegación móvil optimizada
│   ├── public/               # manifest.json e icon.svg PWA
│   └── Dockerfile
├── docker/nginx/             # Reverse proxy Nginx para app.migueltafuro.com
├── docs/                     # SPEC_V1.md y documentación de portafolio
├── docker-compose.yml        # Orquestación avila_db + avila_backend + avila_web
├── .env.example              # Plantilla sanitizada de variables de entorno
├── .gitignore                # Protección de credenciales y respaldos
└── AGENTS.md                 # Orquestador maestro del proyecto
```
