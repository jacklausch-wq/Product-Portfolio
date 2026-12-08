# Build context is the repo root (see docker-compose.yml), so the canonical
# schema in contract/ can be copied in without duplication.
FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt .
# TheengsDecoder is a C++ extension with no prebuilt wheel here, so install the
# build toolchain, compile it, then purge the toolchain to keep the image lean.
# The compiled extension links only against libstdc++6 (part of the base image).
RUN apt-get update \
 && apt-get install -y --no-install-recommends cmake g++ \
 && pip install --no-cache-dir -r requirements.txt \
 && apt-get purge -y --auto-remove cmake g++ \
 && rm -rf /var/lib/apt/lists/*

COPY backend/app ./app
COPY contract/schema.sql ./schema.sql

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
