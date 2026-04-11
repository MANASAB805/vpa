FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md openenv.yaml inference.py /app/
COPY src /app/src
COPY server /app/server

RUN pip install --no-cache-dir .

ENV PYTHONPATH=/app/src:/app
ENV PORT=7860

CMD ["sh", "-c", "uvicorn server.app:app --host 0.0.0.0 --port ${PORT:-7860}"]
