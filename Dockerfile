FROM python:3.12-slim

WORKDIR /app
COPY . .

ENV BINGO_HOST=0.0.0.0
ENV PORT=8000
EXPOSE 8000

CMD ["python", "server.py"]
