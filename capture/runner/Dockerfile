# Contenedor efímero de captura: lo crea el lanzador (capture/launcher) para cada host y se
# destruye al terminar. Es lo único que se conecta a los sitios sospechosos.
FROM mcr.microsoft.com/playwright/python:v1.63.0-noble

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir --break-system-packages playwright==1.63.0 pillow==12.3.0 \
    cryptography==44.0.0

COPY capture.py /app/capture.py

# Usuario sin privilegios incluido en la imagen de Playwright.
USER pwuser
WORKDIR /tmp
ENTRYPOINT ["python3", "/app/capture.py"]
