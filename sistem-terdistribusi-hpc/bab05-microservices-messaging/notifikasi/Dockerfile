FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir "nats-py==2.17.0"
COPY consumer_nats.py .
CMD ["python", "-u", "consumer_nats.py"]
