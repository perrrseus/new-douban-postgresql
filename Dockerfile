FROM python:3.13-slim AS runtime-dependencies
WORKDIR /workspace
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

FROM runtime-dependencies AS testing
COPY requirements-test.txt ./
RUN python -m pip install --no-cache-dir -r requirements-test.txt
COPY app app
COPY database database
COPY frontend frontend
COPY scripts scripts
COPY tests tests
COPY pytest.ini ./
CMD ["python", "-m", "pytest", "-m", "not browser"]

FROM runtime-dependencies AS runtime
COPY app app
COPY frontend frontend
COPY scripts scripts
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
