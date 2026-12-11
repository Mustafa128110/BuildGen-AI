FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY buildgen_api/ ./buildgen_api/
CMD ["python", "-m", "buildgen_api"]