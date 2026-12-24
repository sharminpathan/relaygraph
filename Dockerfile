FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd -m -u 10001 relay && mkdir /data && chown relay:relay /data
USER relay
EXPOSE 8765
ENTRYPOINT ["relaygraph-platform","--db","/data/platform.sqlite"]
CMD ["serve","--host","0.0.0.0","--allow-remote"]
