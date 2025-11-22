FROM python:3.12-slim

WORKDIR /app

# Copy only necessary files
COPY requirements.txt /app/requirements.txt
COPY main.py /app/main.py
COPY uploader.py /app/uploader.py
COPY conf /app/conf
# Do not COPY the local `files/` directory into the image by default.
# Mount a host directory at runtime instead (see README) if you need server-side
# access to files inside the container.

RUN python -m pip install --upgrade pip && \
    pip install --no-cache-dir -r /app/requirements.txt

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
