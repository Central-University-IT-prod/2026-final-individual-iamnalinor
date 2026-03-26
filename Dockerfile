FROM python:3.14.3-alpine3.23

WORKDIR /app

ENV PYTHONPATH=/app

# build-base is required for lz4
RUN apk add --no-cache git build-base

COPY requirements/prod.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY onetwo ./onetwo

EXPOSE 8000

CMD python -O -m uvicorn --factory onetwo.app:create_app --host 0.0.0.0 --port 8000
