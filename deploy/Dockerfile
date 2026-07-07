FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY delivery_core ./delivery_core
COPY routing ./routing
COPY mlops ./mlops
COPY knowledge ./knowledge
COPY agents ./agents
COPY integrations ./integrations
COPY api ./api
COPY eval ./eval
COPY data ./data

RUN pip install --no-cache-dir -e .

EXPOSE 8080

CMD ["delivery-api"]
