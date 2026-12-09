FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PORT=8781
EXPOSE 8781
# --no-watchdog: ห้ามปิดตัวเองเมื่อไม่มี tab (สำหรับรันบนเซิร์ฟเวอร์ ไม่ใช่รันบนเครื่อง)
# --no-browser : ไม่ต้องเปิดเบราว์เซอร์เอง (ไม่มีจอบนเซิร์ฟเวอร์)
CMD python main.py --host 0.0.0.0 --port ${PORT} --no-browser --no-watchdog
