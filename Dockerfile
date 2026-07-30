FROM python:3.12-slim-bookworm
WORKDIR /app
COPY app.py test_app.py ./
RUN python -m unittest -v && rm test_app.py
RUN useradd --system --uid 10001 textlens && mkdir /app/data && chown -R textlens:textlens /app
USER textlens
EXPOSE 8080
CMD ["python", "app.py"]
