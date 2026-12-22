FROM python:3.11-slim

WORKDIR /code

COPY requirements.txt .

# Cache pip downloads across builds so large wheels like botocore aren't re-downloaded
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --prefer-binary --default-timeout=120 --retries=10 -r requirements.txt

COPY . .

EXPOSE 80

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "80"]
