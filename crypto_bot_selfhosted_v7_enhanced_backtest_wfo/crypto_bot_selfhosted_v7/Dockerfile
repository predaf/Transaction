FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY . /app

# Default: run GUI (may require X11 on Linux). For headless, run a custom entrypoint or disable GUI.
CMD ["python", "crypto_bot_gui.py"]
