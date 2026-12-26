FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BITEBUDGET_DB=/data/bitebudget.db

WORKDIR /app

# 安裝相依套件（若沒有 requirements.txt，可直接安裝 flask 與 gunicorn）
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py schema.sql ./
COPY static ./static

RUN mkdir -p /data

EXPOSE 5000

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "app:app"]
