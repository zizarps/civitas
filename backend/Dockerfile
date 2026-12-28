FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/srv
WORKDIR /srv

# Dependencies change less often than code, so they get their own layer.
COPY pyproject.toml .
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']))" > /tmp/requirements.txt \
  && pip install --no-cache-dir --upgrade pip \
  && pip install --no-cache-dir -r /tmp/requirements.txt

COPY alembic.ini .
COPY alembic alembic
COPY app app

RUN useradd --system --uid 10001 civitas \
  && mkdir -p /data/attachments \
  && chown -R civitas /data
ENV ATTACHMENTS_DIR=/data/attachments
USER civitas

EXPOSE 8000
# Only Nginx can reach this port, and it overwrites X-Forwarded-For.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
