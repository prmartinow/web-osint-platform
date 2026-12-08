FROM python:3.12-slim

WORKDIR /app
COPY shared /app/shared
COPY dashboard/server.py /app/dashboard/server.py
COPY dashboard/static /app/dashboard/static

ENV DASHBOARD_HOST=0.0.0.0
ENV DASHBOARD_PORT=8091
ENV PYTHONUNBUFFERED=1

EXPOSE 8091
CMD ["python", "/app/dashboard/server.py"]
