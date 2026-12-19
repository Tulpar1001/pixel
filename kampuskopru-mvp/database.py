import hashlib
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "kampuskopru.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def hash_password(password: str) -> str:
    salt = "kampuskopru_hackathon_2026"
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


def init_db() -> None:
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            campus TEXT NOT NULL,
            faculty TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            club TEXT NOT NULL,
            campus TEXT NOT NULL,
            category TEXT NOT NULL,
            date TEXT NOT NULL,
            location TEXT NOT NULL,
            attendees INTEGER NOT NULL DEFAULT 0,
            shuttle_from TEXT NOT NULL,
            shuttle_demand INTEGER NOT NULL DEFAULT 0,
            shuttle_threshold INTEGER NOT NULL DEFAULT 25
        );

        CREATE TABLE IF NOT EXISTS transports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_campus TEXT NOT NULL,
            to_campus TEXT NOT NULL,
            type TEXT NOT NULL,
            time TEXT NOT NULL,
            duration TEXT NOT NULL,
            seats_left INTEGER NOT NULL,
            total_seats INTEGER NOT NULL,
            note TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            host_campus TEXT NOT NULL,
            host_dept TEXT NOT NULL,
            looking_for TEXT NOT NULL,
            target_campus TEXT NOT NULL,
            goal TEXT NOT NULL,
            description TEXT NOT NULL,
            members INTEGER NOT NULL DEFAULT 1,
            needed INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS project_applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            applicant_name TEXT NOT NULL,
            applicant_campus TEXT NOT NULL,
            applicant_dept TEXT NOT NULL,
            note TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS student_event_rsvps (
            student_email TEXT NOT NULL,
            event_id INTEGER NOT NULL,
            PRIMARY KEY (student_email, event_id),
            FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS student_shuttle_requests (
            student_email TEXT NOT NULL,
            event_id INTEGER NOT NULL,
            PRIMARY KEY (student_email, event_id),
            FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS student_transport_seats (
            student_email TEXT NOT NULL,
            transport_id INTEGER NOT NULL,
            PRIMARY KEY (student_email, transport_id),
            FOREIGN KEY (transport_id) REFERENCES transports(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS student_project_applications (
            student_email TEXT NOT NULL,
            project_id INTEGER NOT NULL,
            PRIMARY KEY (student_email, project_id),
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        );
        """
    )

    conn.commit()
    conn.close()


def seed_db() -> None:
    conn = get_connection()
    cur = conn.cursor()

    # 1. Seed Demo Students
    if cur.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO students (email, password_hash, campus, faculty) VALUES (?, ?, ?, ?)",
            [
                ("220315042@ogr.cbu.edu.tr", hash_password("Kampus2026!"), "Turgutlu Kampüsü", "Teknoloji Fakültesi"),
                ("210104018@ogr.cbu.edu.tr", hash_password("Kampus2026!"), "Ana Kampüs (Muradiye)", "Mühendislik Fakültesi"),
                ("230501011@ogr.cbu.edu.tr", hash_password("Kampus2026!"), "Uncubozköy Kampüsü", "Tıp Fakültesi"),
            ],
        )

    # 2. Seed Demo Events
    if cur.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
        cur.executemany(
            """
            INSERT INTO events
            (title, club, campus, category, date, location, attendees, shuttle_from, shuttle_demand, shuttle_threshold)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("Yapay Zeka & Otonom Sistemler Zirvesi", "IEEE & Yazılım Topluluğu", "Ana Kampüs (Muradiye)", "Teknoloji", "24 Aralık, 14:00", "Süleyman Demirel Kültür Merkezi", 142, "Turgutlu Kampüsü", 28, 30),
                ("Gömülü Sistemler & ROS2 Mekatronik Atölyesi", "Turgutlu Teknoloji Kulübü", "Turgutlu Kampüsü", "Teknoloji", "26 Aralık, 13:30", "Teknoloji Fakültesi B-Blok Lab", 64, "Ana Kampüs (Muradiye)", 19, 20),
                ("Kampüsler Arası Akustik Müzik & Tanışma Gecesi", "Müzik ve Sahne Sanatları", "Ana Kampüs (Muradiye)", "Sosyal", "27 Aralık, 18:30", "Muradiye Amfi Alanı", 215, "Turgutlu Kampüsü", 41, 30),
                ("Sağlık Teknolojileri & Biyomedikal İdeathon", "Biyo-İnovasyon Topluluğu", "Uncubozköy Kampüsü", "Kariyer", "29 Aralık, 10:00", "Tıp Fakültesi Konferans Salonu", 88, "Turgutlu Kampüsü", 14, 15),
                ("Start-Up Pitching & Yatırımcı Buluşması", "Girişimcilik ve İnovasyon", "Ana Kampüs (Muradiye)", "Kariyer", "3 Ocak, 15:00", "Teknokent Kuluçka Merkezi", 97, "Turgutlu Kampüsü", 24, 25),
            ],
        )

    # 3. Seed Demo Transports
    if cur.execute("SELECT COUNT(*) FROM transports").fetchone()[0] == 0:
        cur.executemany(
            """
            INSERT INTO transports
            (from_campus, to_campus, type, time, duration, seats_left, total_seats, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("Turgutlu Kampüsü", "Ana Kampüs (Muradiye)", "Ek Servis", "13:00 Hareket • 21:00 Dönüş", "42 dk", 6, 45, "Yapay Zeka Zirvesi için talep bazlı açıldı"),
                ("Turgutlu Kampüsü", "Ana Kampüs (Muradiye)", "Carpool", "13:15 Hareket (3. Sınıf Yazılım)", "35 dk", 2, 4, "Yakıt paylaşımı • Doğrulanmış öğrenci sürücü"),
                ("Ana Kampüs (Muradiye)", "Turgutlu Kampüsü", "Ek Servis", "12:30 Hareket • 17:30 Dönüş", "40 dk", 9, 30, "ROS2 Mekatronik Atölyesi ek midibüsü"),
                ("Turgutlu Kampüsü", "Uncubozköy Kampüsü", "Ek Servis", "09:00 Hareket • 17:00 Dönüş", "38 dk", 4, 18, "Sağlık Teknolojileri İdeathon özel servisi"),
                ("Uncubozköy Kampüsü", "Ana Kampüs (Muradiye)", "Ring", "Her 20 dakikada bir", "22 dk", 14, 35, "Doğrudan kampüs ring hattı"),
            ],
        )

    # 4. Seed Demo Projects
    if cur.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0:
        cur.executemany(
            """
            INSERT INTO projects
            (title, host_campus, host_dept, looking_for, target_campus, goal, description, members, needed)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("Otonom Tarım İHA’sı & Görüntü İşleme", "Ana Kampüs (Muradiye)", "Ziraat & Endüstri Mühendisliği Ekibi", "Yazılım,Mekatronik", "Turgutlu Kampüsü Öncelikli", "TEKNOFEST Tarım Teknolojileri", "Bağ ve zeytinliklerde hastalık tespiti yapacak drone projemiz için uçuş kontrol kartı ve Python/OpenCV ekip arkadaşları arıyoruz.", 4, 2),
                ("KAMPÜSKÖPRÜ Mobil & Web Platformu", "Turgutlu Kampüsü", "Teknoloji Fakültesi Ekibi", "Tasarım,Yazılım", "Ana Kampüs Öncelikli", "Üniversite İçi Girişim & TÜBİTAK", "Çok kampüslü etkinlik ve ulaşım optimizasyonu uygulamamız için UI/UX tasarımı ve büyüme stratejisi ekip arkadaşları arıyoruz.", 3, 2),
                ("Giyilebilir Kalp Ritmi & Düşme Sensörü", "Uncubozköy Kampüsü", "Tıp Fakültesi Araştırma Grubu", "Mekatronik,Yazılım", "Turgutlu Kampüsü Öncelikli", "TÜBİTAK 2209-A Projesi", "Giyilebilir sağlık bilekliğinin PCB/sensör entegrasyonu ve mobil bildirim yazılımı için mühendis arkadaşlar arıyoruz.", 3, 2),
                ("Akıllı Enerji İzleme & Kampüs Karbon Panosu", "Turgutlu Kampüsü", "Mekatronik & Enerji Sistemleri", "Tasarım,Yazılım", "Tüm Kampüsler Açık", "Yeşil Kampüs İnovasyon Yarışması", "Fakülte binalarındaki enerji tüketimini IoT sensörlerle ölçen sistemimize veri görselleştirme geliştirecek takım arkadaşları arıyoruz.", 5, 1),
            ],
        )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    seed_db()
    print(f"Veritabanı hazırlandı: {DB_PATH}")
