FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY requirements.lock.txt .
RUN pip install -r requirements.lock.txt && useradd --create-home --shell /usr/sbin/nologin app
COPY app app
COPY migrations migrations
COPY scripts scripts
COPY alembic.ini .
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
