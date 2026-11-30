FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --create-home botuser && mkdir -p /app/data && chown botuser:botuser /app/data
COPY --chown=botuser:botuser . .
USER botuser
CMD ["python", "main.py"]
