import re
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from database import get_connection, hash_password, init_db, seed_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    seed_db()
    yield


app = FastAPI(
    title="KAMPÜSKÖPRÜ API",
    description="Çok Kampüslü Etkinlik, Ulaşım ve Katılım Optimizasyon Platformu — Hackathon MVP API",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS: Frontend farklı porttan istek atacağı için tüm origin'lere açık
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------- Pydantic Modelleri --------------------
class StudentAuthRequest(BaseModel):
    email: str = Field(..., examples=["220315042@ogr.cbu.edu.tr"])
    password: str = Field(..., min_length=6, examples=["Kampus2026!"])
    campus: str = Field(default="Turgutlu Kampüsü", examples=["Turgutlu Kampüsü"])
    faculty: str = Field(default="Teknoloji Fakültesi", examples=["Teknoloji Fakültesi"])


class StudentResponse(BaseModel):
    id: int
    email: str
    campus: str
    faculty: str
    message: str


class EventCreate(BaseModel):
    title: str = Field(..., min_length=3)
    club: str = Field(..., min_length=2)
    campus: str
    category: str
    date: str
    location: str
    shuttle_from: Optional[str] = None
    shuttle_threshold: int = Field(default=20, ge=5, le=100)


class EventUpdate(BaseModel):
    title: Optional[str] = None
    club: Optional[str] = None
    campus: Optional[str] = None
    category: Optional[str] = None
    date: Optional[str] = None
    location: Optional[str] = None


class ToggleAction(BaseModel):
    delta: int = Field(default=1, description="+1 ekle, -1 geri al")
    student_email: Optional[str] = None


class ProjectCreate(BaseModel):
    title: str = Field(..., min_length=3)
    host_campus: str
    host_dept: str = Field(default="Öğrenci Proje Ekibi")
    looking_for: List[str] = Field(..., min_length=1)
    target_campus: Optional[str] = None
    goal: str
    description: str
    members: int = Field(default=2, ge=1)
    needed: int = Field(default=2, ge=1)


class ProjectUpdate(BaseModel):
    title: Optional[str] = None
    goal: Optional[str] = None
    description: Optional[str] = None
    needed: Optional[int] = Field(default=None, ge=0)


class ProjectApplicationCreate(BaseModel):
    applicant_name: str = Field(..., min_length=2)
    applicant_campus: str
    applicant_dept: str
    note: str = ""
    student_email: Optional[str] = None


# -------------------- Yardımcılar --------------------
def validate_edu_email(email: str) -> str:
    cleaned = email.strip().lower()
    if not re.match(r"^[^\s@]+@([a-z0-9-]+\.)*edu\.tr$", cleaned):
        raise HTTPException(
            status_code=400,
            detail="Yalnızca okulun verdiği .edu.tr uzantılı öğrenci e-posta adresleri kabul edilir.",
        )
    return cleaned


def serialize_project(row) -> dict:
    item = dict(row)
    item["looking_for"] = [s.strip() for s in item["looking_for"].split(",") if s.strip()]
    return item


# -------------------- 1. Sağlık & Öğrenci Girişi / Kayıt --------------------
@app.get("/api/health", tags=["Sistem"])
def health_check():
    return {"status": "ok", "service": "KAMPÜSKÖPRÜ API"}


@app.post("/api/auth/register", response_model=StudentResponse, tags=["Öğrenci Girişi"])
def register_student(payload: StudentAuthRequest):
    email = validate_edu_email(payload.email)
    conn = get_connection()
    cur = conn.cursor()
    existing = cur.execute("SELECT id FROM students WHERE email = ?", (email,)).fetchone()
    if existing:
        conn.close()
        raise HTTPException(status_code=409, detail="Bu öğrenci e-postası zaten kayıtlı.")

    cur.execute(
        "INSERT INTO students (email, password_hash, campus, faculty) VALUES (?, ?, ?, ?)",
        (email, hash_password(payload.password), payload.campus, payload.faculty),
    )
    student_id = cur.lastrowid
    conn.commit()
    conn.close()
    return {
        "id": student_id,
        "email": email,
        "campus": payload.campus,
        "faculty": payload.faculty,
        "message": "Öğrenci kaydı tamamlandı.",
    }


@app.post("/api/auth/login", response_model=StudentResponse, tags=["Öğrenci Girişi"])
def login_student(payload: StudentAuthRequest):
    """Yalnızca veritabanında kayıtlı öğrenci e-postası (.edu.tr) ve doğru şifre ile giriş yapar."""
    email = validate_edu_email(payload.email)
    pwd_hash = hash_password(payload.password)

    conn = get_connection()
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM students WHERE email = ?", (email,)).fetchone()

    if row is None or row["password_hash"] != pwd_hash:
        conn.close()
        raise HTTPException(
            status_code=401,
            detail="Öğrenci e-postası veya şifre hatalı. Yalnızca kayıtlı öğrenci hesapları giriş yapabilir.",
        )

    if row["campus"].strip().lower() != payload.campus.strip().lower():
        conn.close()
        raise HTTPException(
            status_code=401,
            detail="Seçtiğiniz kampüs bilgisi öğrenci kaydınızla eşleşmiyor.",
        )

    if row["faculty"].strip().lower() != payload.faculty.strip().lower():
        conn.close()
        raise HTTPException(
            status_code=401,
            detail="Girdiğiniz fakülte/bölüm bilgisi öğrenci kaydınızla eşleşmiyor.",
        )

    conn.close()
    return {
        "id": row["id"],
        "email": row["email"],
        "campus": row["campus"],
        "faculty": row["faculty"],
        "message": "Öğrenci girişi başarılı.",
    }


@app.get("/api/students/{email}/activity", tags=["Öğrenci Girişi"])
def get_student_activity(email: str):
    """Öğrencinin katıldığı etkinlik, servis talebi, koltuk rezervasyonu ve proje başvurularını getirir."""
    cleaned = email.strip().lower()
    conn = get_connection()
    rsvps = [r["event_id"] for r in conn.execute(
        "SELECT event_id FROM student_event_rsvps WHERE student_email = ?", (cleaned,)
    ).fetchall()]
    shuttles = [r["event_id"] for r in conn.execute(
        "SELECT event_id FROM student_shuttle_requests WHERE student_email = ?", (cleaned,)
    ).fetchall()]
    seats = [r["transport_id"] for r in conn.execute(
        "SELECT transport_id FROM student_transport_seats WHERE student_email = ?", (cleaned,)
    ).fetchall()]
    applications = [r["project_id"] for r in conn.execute(
        "SELECT project_id FROM student_project_applications WHERE student_email = ?", (cleaned,)
    ).fetchall()]
    conn.close()
    return {
        "rsvps": rsvps,
        "shuttles": shuttles,
        "seats": seats,
        "applications": applications,
    }


# -------------------- 2. Etkinlikler CRUD & Katılım / Servis --------------------
@app.get("/api/events", tags=["Etkinlikler"])
def list_events(campus: Optional[str] = Query(None), category: Optional[str] = Query(None)):
    conn = get_connection()
    query = "SELECT * FROM events WHERE 1=1"
    params = []
    if campus and campus != "Tümü":
        query += " AND campus = ?"
        params.append(campus)
    if category and category != "Tümü":
        query += " AND category = ?"
        params.append(category)
    query += " ORDER BY id DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/events/{event_id}", tags=["Etkinlikler"])
def get_event(event_id: int):
    conn = get_connection()
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Etkinlik bulunamadı.")
    return dict(row)


@app.post("/api/events", status_code=201, tags=["Etkinlikler"])
def create_event(payload: EventCreate):
    shuttle_from = payload.shuttle_from or (
        "Ana Kampüs (Muradiye)" if "Turgutlu" in payload.campus else "Turgutlu Kampüsü"
    )
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO events
        (title, club, campus, category, date, location, attendees, shuttle_from, shuttle_demand, shuttle_threshold)
        VALUES (?, ?, ?, ?, ?, ?, 1, ?, 1, ?)
        """,
        (
            payload.title,
            payload.club,
            payload.campus,
            payload.category,
            payload.date,
            payload.location,
            shuttle_from,
            payload.shuttle_threshold,
        ),
    )
    new_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM events WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return dict(row)


@app.put("/api/events/{event_id}", tags=["Etkinlikler"])
def update_event(event_id: int, payload: EventUpdate):
    conn = get_connection()
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Etkinlik bulunamadı.")

    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(f"UPDATE events SET {set_clause} WHERE id = ?", (*updates.values(), event_id))
        conn.commit()

    updated = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    conn.close()
    return dict(updated)


@app.delete("/api/events/{event_id}", tags=["Etkinlikler"])
def delete_event(event_id: int):
    conn = get_connection()
    cur = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Etkinlik bulunamadı.")
    return {"deleted": True, "id": event_id}


@app.post("/api/events/{event_id}/rsvp", tags=["Etkinlikler"])
def toggle_event_rsvp(event_id: int, action: ToggleAction):
    conn = get_connection()
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Etkinlik bulunamadı.")
    email = action.student_email.strip().lower() if action.student_email else None
    delta = 0
    if email:
        exists = conn.execute(
            "SELECT 1 FROM student_event_rsvps WHERE student_email = ? AND event_id = ?",
            (email, event_id),
        ).fetchone()
        if action.delta >= 0 and not exists:
            conn.execute("INSERT INTO student_event_rsvps (student_email, event_id) VALUES (?, ?)", (email, event_id))
            delta = 1
        elif action.delta < 0 and exists:
            conn.execute("DELETE FROM student_event_rsvps WHERE student_email = ? AND event_id = ?", (email, event_id))
            delta = -1
    else:
        delta = 1 if action.delta >= 0 else -1
    new_count = max(0, row["attendees"] + delta)
    conn.execute("UPDATE events SET attendees = ? WHERE id = ?", (new_count, event_id))
    conn.commit()
    updated = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    conn.close()
    return dict(updated)


@app.post("/api/events/{event_id}/shuttle", tags=["Etkinlikler"])
def toggle_event_shuttle(event_id: int, action: ToggleAction):
    conn = get_connection()
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Etkinlik bulunamadı.")
    email = action.student_email.strip().lower() if action.student_email else None
    delta = 0
    if email:
        exists = conn.execute(
            "SELECT 1 FROM student_shuttle_requests WHERE student_email = ? AND event_id = ?",
            (email, event_id),
        ).fetchone()
        if action.delta >= 0 and not exists:
            conn.execute("INSERT INTO student_shuttle_requests (student_email, event_id) VALUES (?, ?)", (email, event_id))
            delta = 1
        elif action.delta < 0 and exists:
            conn.execute("DELETE FROM student_shuttle_requests WHERE student_email = ? AND event_id = ?", (email, event_id))
            delta = -1
    else:
        delta = 1 if action.delta >= 0 else -1
    new_demand = max(0, row["shuttle_demand"] + delta)
    conn.execute("UPDATE events SET shuttle_demand = ? WHERE id = ?", (new_demand, event_id))
    conn.commit()
    updated = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    conn.close()
    return dict(updated)


# -------------------- 3. Ulaşım & Koltuk Rezervasyonu --------------------
@app.get("/api/transports", tags=["Ulaşım"])
def list_transports(
    from_campus: Optional[str] = Query(None),
    to_campus: Optional[str] = Query(None),
    type: Optional[str] = Query(None),
):
    conn = get_connection()
    query = "SELECT * FROM transports WHERE 1=1"
    params = []
    if from_campus:
        query += " AND from_campus = ?"
        params.append(from_campus)
    if to_campus:
        query += " AND to_campus = ?"
        params.append(to_campus)
    if type and type != "Tümü":
        query += " AND type = ?"
        params.append(type)
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/transports/{transport_id}/reserve", tags=["Ulaşım"])
def reserve_transport_seat(transport_id: int, action: ToggleAction):
    conn = get_connection()
    row = conn.execute("SELECT * FROM transports WHERE id = ?", (transport_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Sefer bulunamadı.")

    email = action.student_email.strip().lower() if action.student_email else None
    new_seats = row["seats_left"]
    if email:
        exists = conn.execute(
            "SELECT 1 FROM student_transport_seats WHERE student_email = ? AND transport_id = ?",
            (email, transport_id),
        ).fetchone()
        if action.delta >= 0 and not exists:
            if row["seats_left"] <= 0:
                conn.close()
                raise HTTPException(status_code=400, detail="Bu araçta boş koltuk kalmadı.")
            conn.execute("INSERT INTO student_transport_seats (student_email, transport_id) VALUES (?, ?)", (email, transport_id))
            new_seats = row["seats_left"] - 1
        elif action.delta < 0 and exists:
            conn.execute("DELETE FROM student_transport_seats WHERE student_email = ? AND transport_id = ?", (email, transport_id))
            new_seats = min(row["total_seats"], row["seats_left"] + 1)
    else:
        if action.delta >= 0:
            if row["seats_left"] <= 0:
                conn.close()
                raise HTTPException(status_code=400, detail="Bu araçta boş koltuk kalmadı.")
            new_seats = row["seats_left"] - 1
        else:
            new_seats = min(row["total_seats"], row["seats_left"] + 1)

    conn.execute("UPDATE transports SET seats_left = ? WHERE id = ?", (new_seats, transport_id))
    conn.commit()
    updated = conn.execute("SELECT * FROM transports WHERE id = ?", (transport_id,)).fetchone()
    conn.close()
    return dict(updated)


# -------------------- 4. Ortak Proje & Ekip Köprüsü CRUD --------------------
@app.get("/api/projects", tags=["Proje Köprüsü"])
def list_projects(skill: Optional[str] = Query(None)):
    conn = get_connection()
    rows = conn.execute("SELECT * FROM projects ORDER BY id DESC").fetchall()
    conn.close()
    items = [serialize_project(r) for r in rows]
    if skill and skill != "Tümü":
        items = [p for p in items if skill in p["looking_for"]]
    return items


@app.get("/api/projects/{project_id}", tags=["Proje Köprüsü"])
def get_project(project_id: int):
    conn = get_connection()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Proje ilanı bulunamadı.")
    apps = conn.execute(
        "SELECT * FROM project_applications WHERE project_id = ? ORDER BY id DESC",
        (project_id,),
    ).fetchall()
    conn.close()
    result = serialize_project(row)
    result["applications"] = [dict(a) for a in apps]
    return result


@app.post("/api/projects", status_code=201, tags=["Proje Köprüsü"])
def create_project(payload: ProjectCreate):
    target_campus = payload.target_campus or (
        "Ana Kampüs Öncelikli" if "Turgutlu" in payload.host_campus else "Turgutlu Kampüsü Öncelikli"
    )
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO projects
        (title, host_campus, host_dept, looking_for, target_campus, goal, description, members, needed)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            payload.title,
            payload.host_campus,
            payload.host_dept,
            ",".join(payload.looking_for),
            target_campus,
            payload.goal,
            payload.description,
            payload.members,
            payload.needed,
        ),
    )
    new_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return serialize_project(row)


@app.put("/api/projects/{project_id}", tags=["Proje Köprüsü"])
def update_project(project_id: int, payload: ProjectUpdate):
    conn = get_connection()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Proje ilanı bulunamadı.")

    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(f"UPDATE projects SET {set_clause} WHERE id = ?", (*updates.values(), project_id))
        conn.commit()

    updated = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    conn.close()
    return serialize_project(updated)


@app.delete("/api/projects/{project_id}", tags=["Proje Köprüsü"])
def delete_project(project_id: int):
    conn = get_connection()
    cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Proje ilanı bulunamadı.")
    return {"deleted": True, "id": project_id}


@app.post("/api/projects/{project_id}/apply", status_code=201, tags=["Proje Köprüsü"])
def apply_to_project(project_id: int, payload: ProjectApplicationCreate):
    conn = get_connection()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Proje ilanı bulunamadı.")

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO project_applications (project_id, applicant_name, applicant_campus, applicant_dept, note)
        VALUES (?, ?, ?, ?, ?)
        """,
        (project_id, payload.applicant_name, payload.applicant_campus, payload.applicant_dept, payload.note),
    )
    app_id = cur.lastrowid
    if payload.student_email:
        cur.execute(
            "INSERT OR IGNORE INTO student_project_applications (student_email, project_id) VALUES (?, ?)",
            (payload.student_email.strip().lower(), project_id),
        )
    conn.commit()
    conn.close()
    return {"id": app_id, "project_id": project_id, "status": "Başvuru kaydedildi"}


@app.delete("/api/projects/{project_id}/apply", tags=["Proje Köprüsü"])
def withdraw_project_application(project_id: int, student_email: str = Query(...)):
    """Öğrencinin yaptığı proje başvurusunu geri çeker."""
    cleaned = student_email.strip().lower()
    conn = get_connection()
    cur = conn.execute(
        "DELETE FROM student_project_applications WHERE project_id = ? AND student_email = ?",
        (project_id, cleaned),
    )
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Geri çekilecek başvuru bulunamadı.")
    return {"withdrawn": True, "project_id": project_id, "student_email": cleaned}
