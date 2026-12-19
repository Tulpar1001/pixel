# KAMPÜSKÖPRÜ — 48 Saatlik Hackathon MVP (FastAPI + SQLite + Frontend)

## 1. Kurulum
```bash
pip install -r requirements.txt
```

## 2. Backend Sunucusunu Başlatma
```bash
uvicorn main:app --reload --port 8000
```
- Swagger API Dokümantasyonu: `http://127.0.0.1:8000/docs`
- SQLite veritabanı (`kampuskopru.db`) ve örnek veriler ilk açılışta otomatik oluşur.

## 3. Frontend'i Açma
`index.html` dosyasını tarayıcıda açın (veya `python -m http.server 5500` ile çalıştırın).
Frontend otomatik olarak `http://127.0.0.1:8000/api` adresine bağlanır; sunucu kapalıysa yerleşik demo verileriyle çalışmaya devam eder.

### Demo Öğrenci Hesapları
- `220315042@ogr.cbu.edu.tr` / `Kampus2026!` (Turgutlu Kampüsü - Teknoloji Fakültesi)
- `210104018@ogr.cbu.edu.tr` / `Kampus2026!` (Ana Kampüs - Mühendislik Fakültesi)
