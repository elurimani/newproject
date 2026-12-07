import os, json, random, secrets, datetime as dt
from typing import Dict, List, Optional
import jwt
from fastapi import FastAPI, APIRouter, Depends, HTTPException, UploadFile, File, Form, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import Base, engine, get_db, SessionLocal, JWT_SECRET, DEV_MODE, ADMIN_MOBILES
from models import *
import ai_service as ai
from content import PLACEMENT, PLACEMENT_SPEAKING, SCENARIOS, DAYS
from seed import seed, add_day

Base.metadata.create_all(engine)
with SessionLocal() as _db: seed(_db)

app = FastAPI(title="Enlango English Platform")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
api = APIRouter(prefix="/api")
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads"); os.makedirs(UPLOAD_DIR, exist_ok=True)

# ---------- helpers ----------
def clean_mobile(m: str) -> str:
    d = "".join(c for c in m if c.isdigit())[-10:]
    if len(d) != 10: raise HTTPException(400, "Enter a 10-digit mobile number")
    return d

def send_sms(mobile: str, code: str):
    # TODO production: connect MSG91 / Twilio / Fast2SMS here.
    print(f"[OTP] {mobile}: {code}")

def current_user(authorization: str = Header(None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.startswith("Bearer "): raise HTTPException(401, "Login required")
    try: uid = jwt.decode(authorization[7:], JWT_SECRET, algorithms=["HS256"])["uid"]
    except Exception: raise HTTPException(401, "Session expired. Login again")
    u = db.get(User, uid)
    if not u: raise HTTPException(401, "User not found")
    return u

def admin_user(u: User = Depends(current_user)):
    if not u.is_admin: raise HTTPException(403, "Admin only")
    return u

def progress_of(db, uid) -> UserProgress:
    p = db.query(UserProgress).filter_by(user_id=uid).first()
    if not p: p = UserProgress(user_id=uid, current_day=1); db.add(p); db.commit()
    return p

def touch(db, p: UserProgress, xp=0):
    today = dt.date.today()
    last = p.last_active.date() if p.last_active else None
    if last != today:
        p.streak = (p.streak or 0) + 1 if last == today - dt.timedelta(days=1) else 1
    p.last_active = dt.datetime.utcnow(); p.xp = (p.xp or 0) + xp; db.commit()

# ---------- auth ----------
class RegisterIn(BaseModel):
    name: str = ""
    mobile: str

def issue_otp(db, mobile):
    code = f"{random.randint(0, 999999):06d}"
    db.add(Otp(mobile=mobile, code=code, expires_at=dt.datetime.utcnow() + dt.timedelta(minutes=10))); db.commit()
    send_sms(mobile, code); return code

@api.post("/auth/register")
def register(b: RegisterIn, db: Session = Depends(get_db)):
    mobile = clean_mobile(b.mobile)
    u = db.query(User).filter_by(mobile=mobile).first()
    if not u:
        if not b.name.strip(): raise HTTPException(400, "Enter your name")
        u = User(name=b.name.strip()[:100], mobile=mobile, is_admin=mobile in ADMIN_MOBILES); db.add(u); db.commit()
        db.add(UserProfile(user_id=u.id)); db.commit()
    code = issue_otp(db, mobile)
    return {"message": "OTP sent", "dev_otp": code if DEV_MODE else None}

@api.post("/auth/login")
def login(b: RegisterIn, db: Session = Depends(get_db)):
    mobile = clean_mobile(b.mobile)
    if not db.query(User).filter_by(mobile=mobile).first(): raise HTTPException(404, "Number not registered. Please sign up")
    code = issue_otp(db, mobile)
    return {"message": "OTP sent", "dev_otp": code if DEV_MODE else None}

class OtpIn(BaseModel):
    mobile: str
    otp: str

@api.post("/auth/verify-otp")
def verify(b: OtpIn, db: Session = Depends(get_db)):
    mobile = clean_mobile(b.mobile)
    o = db.query(Otp).filter_by(mobile=mobile, code=b.otp.strip(), used=False).order_by(Otp.id.desc()).first()
    if not o or o.expires_at < dt.datetime.utcnow(): raise HTTPException(400, "Wrong or expired OTP")
    o.used = True
    u = db.query(User).filter_by(mobile=mobile).first(); u.verified = True; db.commit()
    token = jwt.encode({"uid": u.id, "exp": dt.datetime.utcnow() + dt.timedelta(days=30)}, JWT_SECRET, algorithm="HS256")
    prof = db.query(UserProfile).filter_by(user_id=u.id).first()
    return {"token": token, "user": {"id": u.id, "name": u.name}, "placement_done": prof.placement_done}

@api.get("/config")
def config(): return {"tts": ai.tts_enabled(), "llm": ai.llm_enabled(), "stt": ai.stt_enabled(), "scenarios": SCENARIOS}

# ---------- users ----------
@api.get("/users/profile")
def profile(u: User = Depends(current_user), db: Session = Depends(get_db)):
    pr = db.query(UserProfile).filter_by(user_id=u.id).first(); p = progress_of(db, u.id)
    lv = db.query(EnglishLevel).filter_by(code=pr.level_code).first()
    return {"name": u.name, "mobile": u.mobile, "joined": u.created_at.date().isoformat(), "goal": pr.goal,
            "level": {"code": pr.level_code, "name": lv.name if lv else ""}, "placement_done": pr.placement_done,
            "xp": p.xp, "streak": p.streak, "is_admin": u.is_admin}

class ProfileIn(BaseModel):
    name: Optional[str] = None
    goal: Optional[str] = None

@api.put("/users/profile")
def update_profile(b: ProfileIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    if b.name: u.name = b.name[:100]
    if b.goal: db.query(UserProfile).filter_by(user_id=u.id).first().goal = b.goal[:200]
    db.commit(); return {"ok": True}

# ---------- placement ----------
@api.post("/placement/start")
def placement_start(u: User = Depends(current_user), db: Session = Depends(get_db)):
    t = PlacementTest(user_id=u.id); db.add(t); db.commit()
    qs = [{k: v for k, v in q.items() if k != "answer"} for q in PLACEMENT]
    return {"test_id": t.id, "questions": qs, "speaking_target": PLACEMENT_SPEAKING}

class PlacementIn(BaseModel):
    test_id: int
    answers: Dict[str, str]
    speaking_score: float = 0

def level_for(db, pct):
    lv = db.query(EnglishLevel).filter(EnglishLevel.min_score <= pct).order_by(EnglishLevel.min_score.desc()).first()
    return lv

@api.post("/placement/submit")
def placement_submit(b: PlacementIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.get(PlacementTest, b.test_id)
    if not t or t.user_id != u.id: raise HTTPException(404, "Test not found")
    correct = 0
    for q in PLACEMENT:
        a = b.answers.get(q["id"], ""); ok = ai.norm(a) == ai.norm(q["answer"]); correct += ok
        db.add(PlacementAnswer(test_id=t.id, qid=q["id"], answer=a, correct=ok))
    pct = correct / len(PLACEMENT) * 90 + max(0, min(100, b.speaking_score)) * 0.1
    lv = level_for(db, pct)
    t.score, t.speaking_score, t.level_code, t.submitted = round(pct, 1), b.speaking_score, lv.code, True
    pr = db.query(UserProfile).filter_by(user_id=u.id).first(); pr.level_code, pr.placement_done = lv.code, True
    p = progress_of(db, u.id); p.current_day = max(p.current_day, lv.start_day); db.commit()
    return {"score": t.score, "correct": correct, "total": len(PLACEMENT), "level": {"code": lv.code, "name": lv.name}, "start_day": p.current_day}

@api.get("/placement/result")
def placement_result(u: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.query(PlacementTest).filter_by(user_id=u.id, submitted=True).order_by(PlacementTest.id.desc()).first()
    if not t: raise HTTPException(404, "Take the placement test first")
    lv = db.query(EnglishLevel).filter_by(code=t.level_code).first()
    return {"score": t.score, "level": {"code": lv.code, "name": lv.name}, "date": t.created_at.date().isoformat()}

# ---------- courses / lessons ----------
def day_status(db, uid):
    p = progress_of(db, uid); out = []
    passed = {r[0] for r in db.query(Assessment.day_id).join(AssessmentResult, AssessmentResult.assessment_id == Assessment.id)
              .filter(AssessmentResult.user_id == uid, AssessmentResult.passed == True).all()}
    for d in db.query(CourseDay).order_by(CourseDay.day_number).all():
        ls = [l.id for l in db.query(Lesson).filter_by(day_id=d.id).all()]
        done = db.query(LessonProgress).filter(LessonProgress.user_id == uid, LessonProgress.lesson_id.in_(ls), LessonProgress.completed == True).count() if ls else 0
        out.append({"id": d.id, "day": d.day_number, "title": d.title, "title_te": d.title_te, "lessons": len(ls),
                    "done": done, "passed": d.id in passed, "unlocked": d.day_number <= p.current_day})
    return out

@api.get("/courses")
def courses(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": c.id, "title": c.title, "description": c.description,
             "days": db.query(CourseDay).filter_by(course_id=c.id).count()} for c in db.query(Course).all()]

@api.get("/courses/{course_id}/days")
def course_days(course_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return day_status(db, u.id)

@api.get("/days/{day_id}")
def day_detail(day_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    d = db.get(CourseDay, day_id)
    if not d: raise HTTPException(404, "Day not found")
    if d.day_number > progress_of(db, u.id).current_day: raise HTTPException(403, "Pass the previous day's test to unlock this day")
    done = {x.lesson_id for x in db.query(LessonProgress).filter_by(user_id=u.id, completed=True).all()}
    ls = db.query(Lesson).filter_by(day_id=day_id).order_by(Lesson.order).all()
    return {"id": d.id, "day": d.day_number, "title": d.title, "title_te": d.title_te,
            "lessons": [{"id": l.id, "order": l.order, "kind": l.kind, "title": l.title, "title_te": l.title_te, "done": l.id in done} for l in ls]}

@api.get("/lessons/{lesson_id}")
def lesson(lesson_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    l = db.get(Lesson, lesson_id)
    if not l: raise HTTPException(404, "Lesson not found")
    d = db.get(CourseDay, l.day_id)
    if d.day_number > progress_of(db, u.id).current_day: raise HTTPException(403, "Lesson locked")
    done = db.query(LessonProgress).filter_by(user_id=u.id, lesson_id=l.id, completed=True).first() is not None
    return {"id": l.id, "kind": l.kind, "title": l.title, "title_te": l.title_te, "video_url": l.video_url,
            "content": json.loads(l.content), "done": done, "day_id": d.id, "day": d.day_number}

@api.post("/lessons/{lesson_id}/complete")
def lesson_complete(lesson_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    lp = db.query(LessonProgress).filter_by(user_id=u.id, lesson_id=lesson_id).first()
    new = not (lp and lp.completed)
    if not lp: lp = LessonProgress(user_id=u.id, lesson_id=lesson_id); db.add(lp)
    lp.completed, lp.completed_at = True, dt.datetime.utcnow(); db.commit()
    touch(db, progress_of(db, u.id), 10 if new else 0)
    return {"ok": True}

# ---------- practice ----------
def q_public(q): return {"id": q.id, "kind": q.kind, "prompt": q.prompt, "options": json.loads(q.options)}

@api.get("/practice/day/{day_id}")
def practice_questions(day_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [q_public(q) for q in db.query(PracticeQuestion).filter_by(day_id=day_id).all()]

class PracticeIn(BaseModel):
    question_id: int
    answer: str

@api.post("/practice/submit")
def practice_submit(b: PracticeIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    q = db.get(PracticeQuestion, b.question_id)
    if not q: raise HTTPException(404, "Question not found")
    ok = ai.norm(b.answer) == ai.norm(q.answer)
    db.add(PracticeAnswer(user_id=u.id, question_id=q.id, answer=b.answer, correct=ok)); db.commit()
    touch(db, progress_of(db, u.id), 2 if ok else 0)
    return {"correct": ok, "answer": q.answer, "hint_te": q.hint_te}

# ---------- speaking + AI teacher ----------
@api.post("/speaking/evaluate")
async def speaking_evaluate(target_text: str = Form(...), client_transcript: str = Form(""), audio: Optional[UploadFile] = File(None),
                            u: User = Depends(current_user), db: Session = Depends(get_db)):
    transcript, path = None, ""
    if audio:
        data = await audio.read()
        if data:
            path = os.path.join(UPLOAD_DIR, f"{u.id}_{secrets.token_hex(6)}.webm"); open(path, "wb").write(data)
            transcript = ai.transcribe(data, audio.filename, audio.content_type)
    if transcript is None: transcript = client_transcript   # browser speech recognition fallback
    r = ai.pronunciation(target_text, transcript)
    s = SpeakingSession(user_id=u.id, target_text=target_text, transcript=transcript, audio_path=path); db.add(s); db.flush()
    db.add(SpeakingFeedback(session_id=s.id, score=r["score"], feedback=r["feedback_en"], details=json.dumps(r["words"])))
    db.commit(); touch(db, progress_of(db, u.id), 5 if r["score"] >= 60 else 1)
    return {"transcript": transcript, **r}

class ChatIn(BaseModel):
    message: str
    scenario: str = "daily"
    history: List[dict] = []

@api.post("/ai/chat")
def ai_chat(b: ChatIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    hist = [{"role": h.get("role", "user") if h.get("role") in ("user", "assistant") else "user", "content": str(h.get("content", ""))[:500]} for h in b.history]
    r = ai.teacher_chat(b.message[:500], SCENARIOS.get(b.scenario, SCENARIOS["daily"]), hist)
    touch(db, progress_of(db, u.id), 3); return r

class TtsIn(BaseModel):
    text: str
    lang: str = "en"

@api.post("/ai/tts")
def ai_tts(b: TtsIn, u: User = Depends(current_user)):
    a = ai.tts(b.text, b.lang)
    if not a: raise HTTPException(501, "Server TTS not configured")
    return {"audio_b64": a}

# ---------- assessments ----------
@api.get("/assessments/day/{day_id}")
def assessment_for_day(day_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.query(Assessment).filter_by(day_id=day_id).first(); d = db.get(CourseDay, day_id)
    if not a or d.day_number > progress_of(db, u.id).current_day: raise HTTPException(403, "Test not available")
    qs = db.query(PracticeQuestion).filter_by(day_id=day_id).all()
    sents = [l for l in db.query(Lesson).filter_by(day_id=day_id, kind="speak").all()]
    target = json.loads(sents[0].content)["sentences"][0][0] if sents else "Hello, how are you?"
    return {"assessment_id": a.id, "title": a.title, "pass_mark": a.pass_mark, "questions": [q_public(q) for q in qs], "speaking_target": target}

class AssessIn(BaseModel):
    assessment_id: int
    answers: Dict[str, str]
    speaking_score: Optional[float] = None

@api.post("/assessments/submit")
def assessment_submit(b: AssessIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(Assessment, b.assessment_id)
    if not a: raise HTTPException(404, "Assessment not found")
    d = db.get(CourseDay, a.day_id)
    qs = db.query(PracticeQuestion).filter_by(day_id=a.day_id).all(); right, wrong = 0, []
    for q in qs:
        given = b.answers.get(str(q.id), "")
        if ai.norm(given) == ai.norm(q.answer): right += 1
        else: wrong.append({"question": q.prompt, "your_answer": given, "correct": q.answer, "hint_te": q.hint_te})
    quiz = right / max(len(qs), 1) * 100
    score = round(quiz * 0.8 + b.speaking_score * 0.2, 1) if b.speaking_score is not None else round(quiz, 1)
    passed = score >= a.pass_mark; tips = ai.revision_tips(d.title, wrong)
    db.add(AssessmentResult(assessment_id=a.id, user_id=u.id, score=score, passed=passed,
                            corrections=json.dumps(wrong, ensure_ascii=False), suggestions=json.dumps(tips, ensure_ascii=False)))
    p = progress_of(db, u.id); unlocked = None
    if passed and d.day_number >= p.current_day:
        last = db.query(func.max(CourseDay.day_number)).scalar()
        if d.day_number < last: p.current_day = d.day_number + 1; unlocked = p.current_day
    db.commit(); touch(db, p, 20 if passed else 5)
    return {"score": score, "passed": passed, "corrections": wrong, "suggestions": tips, "unlocked_day": unlocked}

# ---------- progress / dashboard ----------
@api.get("/progress")
def progress(u: User = Depends(current_user), db: Session = Depends(get_db)):
    p = progress_of(db, u.id); days = day_status(db, u.id)
    results = (db.query(AssessmentResult, Assessment).join(Assessment, Assessment.id == AssessmentResult.assessment_id)
               .filter(AssessmentResult.user_id == u.id).order_by(AssessmentResult.id.desc()).limit(20).all())
    week_ago = dt.datetime.utcnow() - dt.timedelta(days=7)
    weekly = {}
    for x in db.query(LessonProgress).filter(LessonProgress.user_id == u.id, LessonProgress.completed_at >= week_ago).all():
        k = x.completed_at.date().isoformat(); weekly[k] = weekly.get(k, 0) + 1
    week = [{"date": (dt.date.today() - dt.timedelta(days=i)).isoformat()} for i in range(6, -1, -1)]
    for w in week: w["lessons"] = weekly.get(w["date"], 0)
    total = sum(d["lessons"] for d in days); done = sum(d["done"] for d in days)
    return {"current_day": p.current_day, "xp": p.xp, "streak": p.streak, "lessons_done": done, "lessons_total": total,
            "completion_pct": round(done / max(total, 1) * 100), "weekly": week,
            "scores": [{"title": a.title, "score": r.score, "passed": r.passed, "date": r.created_at.date().isoformat()} for r, a in results]}

@api.get("/dashboard")
def dashboard(u: User = Depends(current_user), db: Session = Depends(get_db)):
    pr = db.query(UserProfile).filter_by(user_id=u.id).first(); pg = progress(u, db); days = day_status(db, u.id)
    lv = db.query(EnglishLevel).filter_by(code=pr.level_code).first()
    today = next((d for d in days if d["day"] == pg["current_day"]), days[-1])
    detail = day_detail(today["id"], u, db)
    nxt = next((l for l in detail["lessons"] if not l["done"]), None)
    return {"name": u.name, "placement_done": pr.placement_done, "level": {"code": pr.level_code, "name": lv.name},
            "today": detail, "today_done": sum(l["done"] for l in detail["lessons"]), "next_lesson": nxt, "progress": pg}

# ---------- admin ----------
@api.get("/admin/users")
def admin_users(a: User = Depends(admin_user), db: Session = Depends(get_db)):
    return [{"id": x.id, "name": x.name, "mobile": x.mobile, "joined": x.created_at.isoformat(),
             "day": progress_of(db, x.id).current_day} for x in db.query(User).order_by(User.id.desc()).all()]

class VideoIn(BaseModel):
    video_url: str

@api.put("/admin/lessons/{lesson_id}")
def admin_lesson(lesson_id: int, b: VideoIn, a: User = Depends(admin_user), db: Session = Depends(get_db)):
    l = db.get(Lesson, lesson_id)
    if not l: raise HTTPException(404, "Lesson not found")
    l.video_url = b.video_url; db.commit(); return {"ok": True}

class DayIn(BaseModel):
    title: str
    title_te: str
    words: List[List[str]]      # [["Water","నీళ్లు"], ...] at least 6
    sentences: List[List[str]]  # [["I am hungry.","నాకు ఆకలిగా ఉంది."], ...] at least 3
    grammar_en: str = ""
    grammar_te: str = ""

@api.post("/admin/days")
def admin_add_day(b: DayIn, a: User = Depends(admin_user), db: Session = Depends(get_db)):
    if len(b.words) < 6 or len(b.sentences) < 3: raise HTTPException(400, "Need 6 words and 3 sentences")
    c = db.query(Course).first(); n = (db.query(func.max(CourseDay.day_number)).scalar() or 0) + 1
    pool = [(w[0], w[1]) for w in b.words] + [(w[0], w[1]) for d in DAYS for w in d["words"]]
    day = add_day(db, c.id, n, dict(t=b.title, te=b.title_te, words=b.words, sents=b.sentences, grammar=(b.grammar_en, b.grammar_te)), pool)
    db.commit(); return {"day": n, "id": day.id}

@api.get("/admin/stats")
def admin_stats(a: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {"users": db.query(User).count(), "lessons_completed": db.query(LessonProgress).count(),
            "speaking_sessions": db.query(SpeakingSession).count(), "tests_taken": db.query(AssessmentResult).count()}

app.include_router(api)
app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "..", "frontend"), html=True), name="web")
