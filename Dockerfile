FROM python:3.14-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

USER nobody
EXPOSE 8000
# Streams never end by themselves, so shutdown needs a time limit.
CMD ["uvicorn", "crypto_py_grid.main:app", "--host", "0.0.0.0", "--port", "8000", \
    "--no-access-log", "--timeout-graceful-shutdown", "5"]
