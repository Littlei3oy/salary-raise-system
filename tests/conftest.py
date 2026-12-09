import os
import sys

# ให้ import app.* ได้เมื่อรัน pytest จากโฟลเดอร์ใดก็ตาม (ไฟล์เทสอยู่ใน tests/ ส่วนโค้ดอยู่ที่ราก)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
