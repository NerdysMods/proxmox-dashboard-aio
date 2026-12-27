FROM python:3.13-alpine
WORKDIR /srv
COPY app ./app
RUN adduser -D -H -u 10001 dash && mkdir /data && chown dash /data
USER dash
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD wget -qO- http://127.0.0.1:8080/healthz >/dev/null || exit 1
CMD ["python", "-m", "app"]
