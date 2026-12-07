import json, random
from sqlalchemy.orm import Session
from models import *
from content import DAYS, LEVELS

def add_day(db: Session, course_id: int, n: int, d: dict, pool: list):
    day = CourseDay(course_id=course_id, day_number=n, title=d["t"], title_te=d["te"]); db.add(day); db.flush()
    L = [("words","Words","పదాలు",{"words":d["words"]}),
         ("sentences","Sentences","వాక్యాలు",{"sentences":d["sents"]}),
         ("grammar","Grammar tip","వ్యాకరణ చిట్కా",{"grammar":d["grammar"],"sentences":d["sents"][:2]}),
         ("speak","Speak it","మాట్లాడండి",{"sentences":d["sents"]})]
    for i,(k,t,te,c) in enumerate(L,1):
        db.add(Lesson(day_id=day.id, order=i, kind=k, title=f"{d['t']}: {t}", title_te=te, content=json.dumps(c, ensure_ascii=False)))
    ens = [w[0] for w in pool]; tes = [w[1] for w in pool]
    for en, te in d["words"][:4]:
        opts = random.sample([x for x in ens if x != en], 3) + [en]; random.shuffle(opts)
        db.add(PracticeQuestion(day_id=day.id, kind="translate", prompt=f"'{te}' ఇంగ్లీష్‌లో ఏమిటి?", options=json.dumps(opts), answer=en, hint_te=f"{te} = {en}"))
    for en, te in d["sents"][:2]:
        toks = en.rstrip(".?!").split(); random.shuffle(toks)
        db.add(PracticeQuestion(day_id=day.id, kind="sentence", prompt=te, options=json.dumps(toks), answer=en.rstrip(".?!"), hint_te=en))
    for en, te in d["words"][4:6]:
        opts = random.sample([x for x in tes if x != te], 3) + [te]; random.shuffle(opts)
        db.add(PracticeQuestion(day_id=day.id, kind="listening", prompt=en, options=json.dumps(opts, ensure_ascii=False), answer=te, hint_te=f"{en} = {te}"))
    db.add(Assessment(day_id=day.id, kind="weekly" if n % 7 == 0 else "daily", title=f"Day {n} test: {d['t']}", pass_mark=60))
    return day

def seed(db: Session):
    if db.query(Course).count(): return
    for c,n,m,s in LEVELS: db.add(EnglishLevel(code=c, name=n, min_score=m, start_day=s))
    course = Course(title="30-Day English Communication Course", description="Telugu to English, zero to confident"); db.add(course); db.flush()
    pool = [w for d in DAYS for w in d["words"]]
    for i, d in enumerate(DAYS, 1): add_day(db, course.id, i, d, pool)
    db.commit()
