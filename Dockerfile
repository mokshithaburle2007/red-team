# NOTE: not build-tested by the author. Run: docker build -t gauntlet . && docker run -p 8000:8000 --env-file .env gauntlet
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["python", "run.py", "--host", "0.0.0.0", "--port", "8000"]
