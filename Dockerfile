FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_DEBUG=false \
    PORT=5000

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p outputs

EXPOSE 5000

CMD ["sh", "-c", "gunicorn --workers 1 --threads 4 --timeout 120 -b 0.0.0.0:${PORT:-5000} server:app"]
