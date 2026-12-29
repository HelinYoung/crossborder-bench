# harbor-canary GUID {{CANARY}}
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# TODO: copy your read-only input snapshot into /app/data
COPY data/ /app/data/
RUN mkdir -p /app/out
