FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home app && mkdir /app && chown app:app /app
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

USER app
COPY --chown=app:app . .

# The database is built into the image, so the container starts ready to serve.
RUN python manage.py migrate --no-input \
    && python manage.py load_places \
    && python manage.py load_fuel_prices \
    && python manage.py collectstatic --no-input

EXPOSE 8000

# One worker: the trip cache and the station index live in process memory.
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "8"]
