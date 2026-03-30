FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml uv.lock README.md openenv.yaml inference.py /app/
COPY src /app/src

RUN pip install uv && uv sync --frozen --no-dev

ENV PYTHONPATH=/app/src
ENV PORT=8000

CMD ["uv", "run", "uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "8000"]
