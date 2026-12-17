FROM apache/superset:latest

USER root

# Ставим драйвер ClickHouse (clickhousedb://), Postgres и Redis в venv Superset
RUN SITE_PACKAGES=$(/app/.venv/bin/python -c "import site; print(site.getsitepackages()[0])") && \
    /usr/local/bin/pip install --no-cache-dir \
        --target="${SITE_PACKAGES}" \
        "clickhouse-connect>=0.8.0" \
        "psycopg2-binary>=2.9.9" \
        "redis>=5.0.0"

COPY --chown=superset:superset superset_config.py /app/pythonpath/superset_config.py
COPY --chown=superset:superset provision_superset.py /app/provision_superset.py
COPY --chown=superset:superset entrypoint.sh /app/superset-entrypoint.sh

RUN sed -i 's/\r$//' /app/superset-entrypoint.sh && chmod +x /app/superset-entrypoint.sh

USER superset
EXPOSE 8088
CMD ["/app/superset-entrypoint.sh"]
