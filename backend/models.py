import datetime as dt
from sqlalchemy import Column, Integer, String, Text, Boolean, Float, DateTime, ForeignKey
from database import Base

now = dt.datetime.utcnow

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    mobile = Column(String(15), unique=True, nullable=False, index=True)
    is_admin = Column(Boolean, default=False)
    verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=now)

class Otp(Base):
    __tablename__ = "otps"
    id = Column(Integer, primary_key=True)
    mobile = Column(String(15), index=True)
    code = Column(String(6))
    expires_at = Column(DateTime)
    used = Column(Boolean, default=False)

class UserProfile(Base):
    __tablename__ = "user_profiles"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True)
    level_code = Column(String(10), default="A0")
    goal = Column(String(200), default="Speak confidently")
    placement_done = Column(Boolean, default=False)

class EnglishLevel(Base):
    __tablename__ = "english_levels"
    id = Column(Integer, primary_key=True)
    code = Column(String(10), unique=True)
    name = Column(String(60))
    min_score = Column(Float)
    start_day = Column(Integer)

class PlacementTest(Base):
    __tablename__ = "placement_tests"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    score = Column(Float, default=0)
    speaking_score = Column(Float, default=0)
    level_code = Column(String(10))
    submitted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=now)

class PlacementAnswer(Base):
    __tablename__ = "placement_answers"
    id = Column(Integer, primary_key=True)
    test_id = Column(Integer, ForeignKey("placement_tests.id"))
    qid = Column(String(20))
    answer = Column(Text)
    correct = Column(Boolean)

class Course(Base):
    __tablename__ = "courses"
    id = Column(Integer, primary_key=True)
    title = Column(String(150))
    description = Column(Text)

class CourseDay(Base):
    __tablename__ = "course_days"
    id = Column(Integer, primary_key=True)
    course_id = Column(Integer, ForeignKey("courses.id"))
    day_number = Column(Integer)
    title = Column(String(150))
    title_te = Column(String(150))

class Lesson(Base):
    __tablename__ = "lessons"
    id = Column(Integer, primary_key=True)
    day_id = Column(Integer, ForeignKey("course_days.id"))
    order = Column(Integer)
    kind = Column(String(20))   # words | sentences | grammar | speak
    title = Column(String(150))
    title_te = Column(String(150))
    video_url = Column(String(500), default="")   # admin can paste a 3-minute video link (mp4 or YouTube embed)
    content = Column(Text)      # JSON

class LessonProgress(Base):
    __tablename__ = "lesson_progress"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    lesson_id = Column(Integer, ForeignKey("lessons.id"))
    completed = Column(Boolean, default=False)
    completed_at = Column(DateTime)

class PracticeQuestion(Base):
    __tablename__ = "practice_questions"
    id = Column(Integer, primary_key=True)
    day_id = Column(Integer, ForeignKey("course_days.id"), index=True)
    kind = Column(String(20))   # translate | sentence | listening
    prompt = Column(Text)
    options = Column(Text)      # JSON list
    answer = Column(Text)
    hint_te = Column(Text, default="")

class PracticeAnswer(Base):
    __tablename__ = "practice_answers"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    question_id = Column(Integer, ForeignKey("practice_questions.id"))
    answer = Column(Text)
    correct = Column(Boolean)
    created_at = Column(DateTime, default=now)

class SpeakingSession(Base):
    __tablename__ = "speaking_sessions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    target_text = Column(Text)
    transcript = Column(Text)
    audio_path = Column(String(300))
    created_at = Column(DateTime, default=now)

class SpeakingFeedback(Base):
    __tablename__ = "speaking_feedback"
    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("speaking_sessions.id"))
    score = Column(Float)
    feedback = Column(Text)
    details = Column(Text)

class Assessment(Base):
    __tablename__ = "assessments"
    id = Column(Integer, primary_key=True)
    day_id = Column(Integer, ForeignKey("course_days.id"), index=True)
    kind = Column(String(20), default="daily")   # daily | weekly
    title = Column(String(150))
    pass_mark = Column(Float, default=60)

class AssessmentResult(Base):
    __tablename__ = "assessment_results"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    assessment_id = Column(Integer, ForeignKey("assessments.id"))
    score = Column(Float)
    passed = Column(Boolean)
    corrections = Column(Text)
    suggestions = Column(Text)
    created_at = Column(DateTime, default=now)

class UserProgress(Base):
    __tablename__ = "user_progress"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True)
    current_day = Column(Integer, default=1)
    xp = Column(Integer, default=0)
    streak = Column(Integer, default=0)
    last_active = Column(DateTime)
