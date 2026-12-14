FROM mcr.microsoft.com/playwright/python:v1.49.1-noble

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY profile_data.json ./profile_data.json
COPY src ./src

ENV PYTHONUNBUFFERED=1
CMD ["python", "-u", "-m", "src.main"]
