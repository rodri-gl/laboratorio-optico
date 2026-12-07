# Imagen para Hugging Face Spaces (SDK Docker). También sirve para cualquier servidor con Docker.
FROM python:3.13-slim

# El lector STEP (OCP) necesita la biblioteca de OpenGL del sistema aunque no dibuje nada.
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1
WORKDIR $HOME/app

COPY --chown=user requirements.txt requirements-cad.txt ./
RUN pip install --no-cache-dir --user -r requirements.txt -r requirements-cad.txt

COPY --chown=user . .

EXPOSE 7860
CMD ["python", "-m", "optica", "web", "--host", "0.0.0.0", "--port", "7860", "--public", "--no-browser"]
