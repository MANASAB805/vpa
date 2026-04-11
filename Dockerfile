FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt README.md openenv.yaml inference.py /app/
COPY src /app/src
COPY server /app/server

RUN python3 -m venv .venv
RUN source .venv/bin/activate
RUN pip install --no-cache-dir -r requirements.txt

ENV PYTHONPATH=/app/src:/app
ENV PORT=7860

CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "7860"]
