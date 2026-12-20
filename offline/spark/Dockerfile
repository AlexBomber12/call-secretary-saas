FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=bind,source=.run/wheels,target=/wheels,readonly \
    pip install --no-cache-dir --no-index --find-links=/wheels --require-hashes -r requirements.txt
COPY lab.py run.py asr.py assets.py voices.json test_lab.py ./
USER 65532:65532
ENTRYPOINT ["python","-B","-u","lab.py"]
