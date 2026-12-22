FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends calculix-ccx \
      libglu1-mesa libgl1 libxrender1 libxcursor1 libxft2 libxinerama1 libxi6 libgomp1 fonts-dejavu-core \
 && dpkg-query -W -f '${Version}' calculix-ccx > /opt/ccx-version && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt
RUN useradd -u 1000 -m rechner && mkdir /daten /ablage && chown rechner /daten /ablage
COPY app /app
COPY tests /tests
WORKDIR /app
USER rechner
ENV PYTHONDONTWRITEBYTECODE=1
VOLUME /daten
EXPOSE 8106
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8106", "--no-access-log"]
