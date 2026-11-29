FROM python:3.14-slim

WORKDIR /app

COPY requirements.txt .
COPY pip-packages/ /tmp/pip-packages/
RUN pip install --no-cache-dir --no-index --find-links=/tmp/pip-packages -r requirements.txt \
    && rm -rf /tmp/pip-packages

COPY . .

EXPOSE 5321

CMD ["gunicorn", "--bind", "0.0.0.0:5321", "run:app"]