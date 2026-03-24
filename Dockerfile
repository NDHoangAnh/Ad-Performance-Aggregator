FROM python:3.12-slim

LABEL maintainer="NDHoangAnh"
LABEL description="Ad Data Aggregator"

WORKDIR /app

COPY process_ads.py .

RUN mkdir -p /app/results

ENTRYPOINT ["python", "process_ads.py"]
CMD ["--input", "ad_data.csv", "--output", "results/"]
