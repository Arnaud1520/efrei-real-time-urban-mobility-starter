FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY starter/ ./starter/
COPY data_pipeline/ ./data_pipeline/

CMD ["python", "-m", "data_pipeline.etl"]