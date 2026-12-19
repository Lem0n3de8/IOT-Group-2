# One image for both services (Comm. C and D); pi/docker-compose.yml picks which one runs.
FROM python:3.11-slim
WORKDIR /srv
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY common ./common
COPY facilities_service ./facilities_service
COPY calendar_service ./calendar_service
COPY data/room_facilities_data.json ./data/
RUN useradd --system --no-create-home comm && mkdir /var/lib/comm && chown comm /var/lib/comm
USER comm
