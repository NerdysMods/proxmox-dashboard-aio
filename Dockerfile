FROM python:3.13-alpine
WORKDIR /srv
# Pillow makes small previews of camera events. If there's no build for your kind of computer, the full pictures are used
RUN pip install --no-cache-dir --only-binary=:all: pillow==13.0.0 || echo "No Pillow here, carrying on without it"
COPY app ./app
RUN adduser -D -H -u 10001 dash && mkdir /data && chown dash /data
USER dash
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD wget -qO- http://127.0.0.1:8080/healthz >/dev/null || exit 1
CMD ["python", "-m", "app"]
