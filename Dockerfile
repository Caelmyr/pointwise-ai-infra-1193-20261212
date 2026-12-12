FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/src
COPY src /app/src
COPY fixtures /app/fixtures
EXPOSE 8000
CMD ["python3", "-m", "blindroll", "--db", "/var/lib/blindroll/release.sqlite3", "serve", "--host", "0.0.0.0", "--port", "8000"]
