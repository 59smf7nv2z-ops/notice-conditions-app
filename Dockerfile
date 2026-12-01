# 로컬 개발이 기본이다. 국내 클라우드로 옮길 때 이 이미지를 쓴다(배포는 별도 단계).
# HWP → DOCX 변환(상급자 보고서 틀)에 LibreOffice, 한글 출력에 나눔 글꼴이 필요하다.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_DATA_DIR=/data

RUN apt-get update \
 && apt-get install -y --no-install-recommends libreoffice-writer fonts-nanum \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# DB·캐시·올린 파일은 볼륨에 둔다(컨테이너를 다시 만들어도 남게). 키는 실행할 때 환경변수로 넘긴다(.env는 이미지에 넣지 않음)
VOLUME /data
EXPOSE 8501
CMD ["streamlit", "run", "app/main.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
