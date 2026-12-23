FROM python:3.13-slim

WORKDIR /app

# Install dependencies first for better layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code and existing state/articles snapshot
COPY scraper.py uploader.py main.py ./
COPY data/ ./data/

# Run unbuffered so logs stream immediately
ENV PYTHONUNBUFFERED=1

CMD ["python", "main.py"]