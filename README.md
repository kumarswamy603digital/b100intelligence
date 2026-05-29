# B100 Intelligence - Nifty 100 Financial Intelligence Platform

A full financial intelligence system for India's top 100 publicly listed companies (Nifty 100). The platform ingests raw financial data, cleans and structures it, analyses it with machine learning, visualises it in professional dashboards, and serves it through a public website and a secured API for third-party partners.

## Project Structure

```
b100intelligence/
├── data/
│   ├── raw/              # Raw extracted CSVs from SQL dump
│   └── clean/            # Cleaned and transformed CSVs
├── etl/
│   ├── 01_extract_from_mysql.py
│   ├── 02_clean_and_transform.py
│   ├── 03_load_to_warehouse.py
│   └── 04_schedule_refresh.py
├── notebooks/
│   ├── 01_eda.ipynb
│   ├── 02_health_scoring.ipynb
│   ├── 03_anomaly_detection.ipynb
│   ├── 04_sector_clustering.ipynb
│   ├── 05_peer_comparison.ipynb
│   └── 06_trend_forecasting.ipynb
├── webapp/
│   ├── config/           # Django project settings
│   ├── companies/        # Company data app
│   ├── api/              # Public API endpoints
│   ├── partners/         # Channel partner API
│   ├── admin_insights/   # Custom admin dashboard
│   ├── templates/        # HTML templates
│   └── static/           # CSS, JS, images
├── docs/                 # Documentation
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── manage.py
```

## Quick Start

### Using Docker (Recommended)
```bash
cp .env.example .env
docker-compose up -d
docker-compose exec web python manage.py migrate
docker-compose exec web python manage.py createsuperuser
```

### Manual Setup
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your database credentials
python manage.py migrate
python manage.py runserver
```

### Running ETL Pipeline
```bash
# Step 1: Extract raw data from SQL dump
python etl/01_extract_from_mysql.py

# Step 2: Clean and transform
python etl/02_clean_and_transform.py

# Step 3: Load to PostgreSQL warehouse
python etl/03_load_to_warehouse.py
```

## Technology Stack

| Category | Tool | Purpose |
|----------|------|---------|
| Web Framework | Django 4.2 + DRF | Website + API |
| Database | PostgreSQL 15 | Star-schema warehouse |
| Background Tasks | Celery + Redis | ETL scheduling, ML scoring |
| Data Processing | pandas, numpy | ETL pipeline |
| ML/Analytics | scikit-learn, scipy | Health scoring, clustering |
| API Docs | drf-spectacular | OpenAPI/Swagger |
| Containerization | Docker Compose | Local development |

## Three Streams

- **Stream A** — Power BI Analytics Dashboards (connects to PostgreSQL)
- **Stream B** — Data Engineering & Python Analytics (ETL + ML)
- **Stream C** — Django Web Application & API (this codebase)
