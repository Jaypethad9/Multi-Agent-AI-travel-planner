FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements-django.txt .
RUN pip install --no-cache-dir -r requirements-django.txt
COPY . .
RUN python manage.py collectstatic --noinput && python manage.py check
CMD ["sh", "-ec", "python manage.py migrate --noinput && exec gunicorn travel_planner.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 3 --timeout 240"]
