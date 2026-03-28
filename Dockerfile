FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt

COPY decision_twin/__init__.py ./decision_twin/__init__.py
COPY decision_twin/agent.py ./decision_twin/agent.py
COPY decision_twin/app ./decision_twin/app
COPY decision_twin/prompts ./decision_twin/prompts

CMD ["sh", "-c", "uvicorn decision_twin.app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
