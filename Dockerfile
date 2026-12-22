FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN if [ -f pyproject.toml ]; then pip install --no-cache-dir .; fi
ENV PYTHONUNBUFFERED=1
CMD ["python", "mcp_server.py"]
