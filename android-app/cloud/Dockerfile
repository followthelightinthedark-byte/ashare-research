FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY android-app/cloud/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY ashare /app/ashare
COPY android-app/backend /app/android-app/backend

WORKDIR /app/android-app/backend
EXPOSE 8000

CMD ["sh", "-c", "python server.py --host 0.0.0.0 --port ${PORT:-8000} --provider ${PROVIDER:-mock} --state-db ${STATE_DB:-/tmp/state.sqlite3}"]
