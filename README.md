# DataMesh-One

**DataMesh-One** is an enterprise data governance, quality, and lineage platform. It connects to source systems, discovers datasets and schemas, profiles data, runs quality rules, tracks lineage, orchestrates pipelines, and provides governance/audit workflows through a single web interface.

Repository: https://github.com/Njbalamani/DATAMESH-ONE

## Key Features

- **Data source management**: Register and test CSV/file and database sources (PostgreSQL/MySQL/SQLAlchemy-supported connectors).
- **Catalog & schema discovery**: Discover datasets, columns, schema versions, tags, and preview data.
- **Data profiling**: Column-level and dataset-level profiling (nulls, distinctness, patterns, PII hints, freshness/quality scores).
- **Data quality**: Define and execute rules (completeness, uniqueness, validity, ranges, freshness, custom checks) with run history.
- **Lineage**: Foreign-key and pipeline lineage graph with upstream/downstream traversal.
- **Pipelines**: Managed transformations/executions with scheduling support (Celery).
- **Governance**: Classifications, dataset access requests/permissions, retention policies.
- **Monitoring & alerts**: Operational checks and alert records.
- **Audit & analytics**: Audit trail and platform analytics dashboards.
- **Security**: JWT auth, role-based access control, org-scoped data access.

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, Recharts/Plotly |
| Backend | Django 6.1, Django REST Framework, SimpleJWT, drf-spectacular |
| Data/Processing | Pandas, NumPy, SQLAlchemy |
| Database | PostgreSQL (primary) |
| Async/Cache | Celery, Redis |
| Auth | JWT (access/refresh) + RBAC |

## Architecture

```mermaid
flowchart LR
    U[User / Browser] --> FE[React + Vite Frontend]
    FE -->|REST /api + JWT| BE[Django REST API]
    BE --> AUTH[Auth & RBAC]
    BE --> CAT[Catalog / Discovery]
    BE --> PROF[Profiling Service]
    BE --> DQ[Quality Engine]
    BE --> LIN[Lineage Service]
    BE --> GOV[Governance]
    BE --> PIPE[Pipelines]
    BE --> AUD[Audit / Analytics / Alerts]

    BE --> PG[(PostgreSQL\nApp DB + Managed Schema)]
    BE --> SRC[(External Sources\nCSV / DBs)]
    BE --> R[(Redis)]
    R --> CW[Celery Worker / Beat]
    CW --> PIPE
    CW --> AUD
```

## Core Workflow

```mermaid
flowchart TD
    A[Register Data Source] --> B[Test Connection]
    B --> C[Discover Schemas/Tables]
    C --> D[Catalog Datasets & Columns]
    D --> E[Profile Dataset]
    D --> F[Define Quality Rules]
    E --> G[Quality Scores & PII Signals]
    F --> H[Run Quality Checks]
    D --> I[Sync/Build Lineage]
    H --> J[Alerts & Monitoring]
    I --> K[Lineage Graph]
    D --> L[Governance: Classify / Access / Retention]
    G --> M[Analytics Dashboard]
    H --> M
    K --> M
    L --> M
    J --> M
```

## Repository Structure

```text
DataMesh-One/
├── backend/                 # Django/DRF API
│   ├── apps/                # Domain apps (accounts, catalog, profiling, quality, lineage, ...)
│   ├── config/              # Django settings/urls/celery/asgi/wsgi
│   ├── services/            # Connectors, discovery, lineage, profiling helpers
│   ├── tests/               # Backend tests
│   ├── manage.py
│   ├── requirements.txt
│   └── .env.example
├── frontend/                # React + TypeScript + Vite UI
│   ├── src/
│   ├── package.json
│   └── vite.config.ts
├── LICENSE
└── README.md
```

## Prerequisites

- Python **3.12+** (project tested with Python 3.12)
- Node.js **18+** and npm
- PostgreSQL **14+** (running and reachable)
- Redis **6+** (required for Celery/background tasks; optional only if tasks are run eagerly)

## Installation & Setup

### 1. Clone

```bash
git clone https://github.com/Njbalamani/DATAMESH-ONE.git
cd DATAMESH-ONE
```

### 2. Backend setup

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:

```powershell
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS/Linux
source .venv/bin/activate
```

Install backend requirements:

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

Create environment file and configure values:

```powershell
# Windows
Copy-Item .env.example .env
```

```bash
# macOS/Linux
cp .env.example .env
```

Minimum `.env` values to review:

```env
SECRET_KEY=change-me
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost,testserver

DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=datameshone
DB_USER=postgres
DB_PASSWORD=your_password

REDIS_URL=redis://127.0.0.1:6379/0
CELERY_BROKER_URL=redis://127.0.0.1:6379/1
CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/2

CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

Create the PostgreSQL database (example):

```sql
CREATE DATABASE datameshone;
```

Run migrations and (optional) seed demo data:

```bash
python manage.py migrate
python manage.py seed_demo
```

Create an admin user (if not using seeded users):

```bash
python manage.py createsuperuser
```

Start the backend API:

```bash
python manage.py runserver 127.0.0.1:8000
```

### 3. Frontend setup

Open a new terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend dev server: `http://localhost:5173` (proxies `/api` to `http://127.0.0.1:8000`).

## Running Background Workers (Optional but Recommended)

Celery is used for scheduled/async tasks (pipelines, monitoring). Run Redis, then:

```bash
# from backend/ (venv active)
celery -A config worker -l info
```

```bash
# from backend/ (venv active)
celery -A config beat -l info
```

For local synchronous execution (no worker), set in `.env`:

```env
CELERY_TASK_ALWAYS_EAGER=True
```

## Build / Production Deployment

### Frontend build

```bash
cd frontend
npm run build
```

This produces static assets in `frontend/dist/`.

### Backend production run (example)

```bash
cd backend
python manage.py collectstatic --noinput
python manage.py migrate
gunicorn config.wsgi:application --bind 0.0.0.0:8000
```

### Production deployment checklist

- Set `DEBUG=False` and a strong `SECRET_KEY`.
- Configure `ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` for your domain.
- Use a managed PostgreSQL instance and secure credentials.
- Run Redis + Celery worker + Celery beat as separate services.
- Serve frontend build via Nginx (or any static host) and reverse-proxy `/api` to Gunicorn.
- Enable HTTPS/TLS and secure cookie/proxy headers at the reverse proxy.
- Set backup/retention policies for PostgreSQL and uploaded media.

### Example Nginx routing (concept)

```nginx
server {
    listen 80;
    server_name your-domain.example;

    root /var/www/datamesh-one/frontend/dist;
    index index.html;

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location / {
        try_files $uri /index.html;
    }
}
```

## API Documentation

When the backend is running:

- Swagger UI: `http://127.0.0.1:8000/api/docs/`
- ReDoc: `http://127.0.0.1:8000/api/redoc/`
- OpenAPI schema: `http://127.0.0.1:8000/api/schema/`

## Useful Commands

```bash
# Backend
python manage.py check
python manage.py test
python manage.py makemigrations
python manage.py migrate
python manage.py seed_demo

# Frontend
npm run dev
npm run typecheck
npm run build
npm run preview
```

## Default Local Ports

| Service | Default |
|---|---|
| Frontend (Vite) | 5173 |
| Backend (Django) | 8000 |
| PostgreSQL | 5432 (configure via `.env`) |
| Redis | 6379 (configure via `.env`) |

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

Copyright (c) 2026 N J Bala Manikantan


