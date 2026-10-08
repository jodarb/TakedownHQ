# Lanzador de capturas: único servicio con acceso al socket de Docker. Solo expone una operación
# (capturar un host) y crea siempre el mismo contenedor con la misma configuración endurecida.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir docker==7.2.0

COPY app.py /app/app.py

EXPOSE 8080
CMD ["python", "/app/app.py"]
