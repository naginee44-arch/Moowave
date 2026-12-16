<p align="center">
  <img src="assets/moowave_logo.png" alt="MooWave Logo" width="140" />
</p>

<h1 align="center">MooWave</h1>

<p align="center">
  <b>FiveM Farm Auto-Helper — Overlay แปะปุ่ม • อ่านเวลาจากจอ • กด H เปิดเมนู • เล่นอีกจอได้</b>
</p>

---

## ฟีเจอร์หลัก (Features)

- **Transparent Overlay แปะทับปุ่มโดยตรง** — ลากกรอบใส 5 ช่องไปแปะทับปุ่ม `กำลังโต` และยืดขนาดให้ตรงกับความละเอียดหน้าจอได้ทันที เมื่อเริ่มทำงานจะล็อกเป็นคลิกทะลุอัตโนมัติ
- **ตรวจจับสีปุ่มอัตโนมัติ** — ตรวจจับทั้งสถานะเปลี่ยนสีเป็น **`ให้อาหาร`** และสถานะโต 100% สีเขียว **`เก็บเกี่ยว`**
- **อ่านเวลาจากจออัตโนมัติ (Windows OCR)** — สแกนตัวเลข `หิวใน M:SS` เหนือปุ่มด้วย Windows OCR ในตัว ไม่ต้องกรอกเวลาเองและไม่ต้องลงโปรแกรมเสริม
- **กด `H` เปิดเมนูเลี้ยงสัตว์อัตโนมัติ** — หากตรวจพบว่าเมนูฟาร์มปิดอยู่ จะกดคีย์ `H` เปิดเมนูให้เอง
- **เล่นเว็บอีกจอได้สบาย (Multi-Monitor Friendly)** — เมื่อถึงเวลากด บอทจะแวบไปกดไล่จากขวาไปซ้าย (`#5 → #1`) ในครั้งเดียว แล้วดีดเมาส์และสลับหน้าต่างกลับมาจอเดิมให้ทันที
- **Zero Runtime Dependencies** — ตัวโปรแกรมใช้เฉพาะ Python Standard Library + Win32 API และ Windows OCR ในตัว

---

## วิธีใช้งาน (Quick Start)

### แบบที่ 1: ใช้ไฟล์ติดตั้ง (แนะนำ)
ดาวน์โหลด **`MooWave_Setup.exe`** หรือ **`MooWave.exe`** จากหน้า [Releases](../../releases) แล้วดับเบิลคลิกใช้งานได้เลย

### แบบที่ 2: รันจาก Source Code
ต้องมี **Windows 10/11** และ **Python 3.10+**

```powershell
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>
python farm_bot.py
```

หรือดับเบิลคลิกที่ `run_bot.bat`

> **ทิป:** หากคลิกในหน้าต่าง FiveM ไม่ติด ให้คลิกขวาที่ `MooWave.exe` (หรือ `run_bot.bat`) แล้วเลือก **Run as administrator**

---

## วิธีตั้งค่าและใช้งานเบื้องต้น

1. เปิดหน้าต่างฟาร์มใน FiveM ให้เห็นปุ่ม `กำลังโต`
2. เปิด **MooWave** ลากกรอบสีฟ้าไปแปะทับปุ่ม `กำลังโต` และลากมุมขวาล่าง (`◢`) ยืดให้ตรงครบทั้ง 5 ช่อง
3. กด **`▶ เริ่มบอท`** (หรือกดปุ่ม **`End`** บนคีย์บอร์ดเพื่อเริ่ม/หยุด)
4. กด **`⚙`** เพื่อปรับแต่งเพิ่มเติม (จำนวนช่อง, ความไวสี, คูลดาวน์, โหมดอ่านเวลาจากจอ, โหมดกด `H` เปิดเมนู)

---

## วิธี Build เป็น `.exe` และตัวติดตั้ง (`MooWave_Setup.exe`)

ติดตั้งแพ็กเกจสำหรับ Build:

```powershell
pip install -r requirements.txt
```

จากนั้นรันสคริปต์ Build:

```powershell
.\build.bat
```

ไฟล์ที่ได้จะอยู่ในโฟลเดอร์ `dist/`:
- `dist/MooWave.exe` — โปรแกรมแบบพกพา (Portable)
- `dist/MooWave_Setup.exe` — ตัวติดตั้ง Windows พร้อมสร้างไอคอน Desktop / Start Menu และตัวถอนการติดตั้ง

---

## โครงสร้างโปรเจกต์

```text
├── assets/
│   ├── moowave.ico          # ไอคอนแอปสำหรับ Windows
│   ├── moowave_logo.png     # โลโก้หลัก (256x256)
│   ├── moowave_96.png       # โลโก้สำหรับหน้าต่างติดตั้ง
│   └── moowave_22.png       # ไอคอนขนาดเล็กบนแถบ HUD
├── farm_bot.py              # โค้ดหลักของโปรแกรม MooWave
├── ocr_timer.ps1            # สคริปต์อ่านตัวเลขเวลาด้วย Windows OCR
├── installer.py             # โค้ดหน้าต่างตัวติดตั้ง (Setup Wizard)
├── run_bot.bat              # ตัวเปิดรันจากซอร์สโค้ด
├── build.bat                # สคริปต์ Build เป็น .exe และ Setup
└── requirements.txt         # แพ็กเกจที่ใช้ตอน Build
```

---

## License

MIT License — ดูรายละเอียดใน [LICENSE](LICENSE)
