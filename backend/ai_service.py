"""AI layer: LLM teacher, speech-to-text, text-to-speech, pronunciation scoring.
All keys are read from environment (backend only). Everything has an offline fallback."""
import os, re, json, difflib, base64
import httpx

def _env(k, d=""): return os.getenv(k, d)
def llm_enabled(): return bool(_env("OPENAI_API_KEY"))
def tts_enabled(): return bool(_env("SARVAM_API_KEY"))
def stt_enabled(): return bool(_env("OPENAI_API_KEY") or _env("SARVAM_API_KEY"))

def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (s or "").lower())).strip()

def llm_json(system: str, user: str, history=None):
    msgs = [{"role": "system", "content": system}] + (history or []) + [{"role": "user", "content": user}]
    r = httpx.post(_env("OPENAI_BASE_URL", "https://api.openai.com/v1") + "/chat/completions",
        headers={"Authorization": "Bearer " + _env("OPENAI_API_KEY")},
        json={"model": _env("OPENAI_MODEL", "gpt-4o-mini"), "messages": msgs, "temperature": 0.5,
              "response_format": {"type": "json_object"}}, timeout=40)
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])

TEACHER = ("You are a friendly English teacher for Telugu-speaking beginners. Scenario: {sc}. "
 "Reply in SIMPLE English (max 2 short sentences) and continue the conversation with one easy question. "
 "Return JSON: {{\"reply\": english reply, \"telugu\": Telugu translation/explanation of your reply, "
 "\"correction\": if the learner's sentence has mistakes give the corrected sentence and a one-line Telugu reason, else empty string}}.")

def teacher_chat(message, scenario, history):
    if llm_enabled():
        try:
            return llm_json(TEACHER.format(sc=scenario), message, history[-8:])
        except Exception as e:
            print("LLM error:", e)
    # fallback (no key)
    fix = ""
    m = norm(message)
    if m.startswith("i is ") or " i is " in m: fix = "Say: 'I am ...' — 'I' తో 'am' వాడాలి."
    return {"reply": "Good try! Tell me more. What do you do every day?",
            "telugu": "బాగుంది! ఇంకా చెప్పండి. మీరు రోజూ ఏమి చేస్తారు?",
            "correction": fix or "(AI key not set: add OPENAI_API_KEY in .env for real corrections)"}

def transcribe(audio: bytes, filename: str, content_type: str):
    try:
        if _env("OPENAI_API_KEY"):
            r = httpx.post(_env("OPENAI_BASE_URL", "https://api.openai.com/v1") + "/audio/transcriptions",
                headers={"Authorization": "Bearer " + _env("OPENAI_API_KEY")},
                data={"model": _env("OPENAI_STT_MODEL", "whisper-1"), "language": "en"},
                files={"file": (filename or "audio.webm", audio, content_type or "audio/webm")}, timeout=60)
            r.raise_for_status(); return r.json().get("text", "")
        if _env("SARVAM_API_KEY"):
            r = httpx.post("https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": _env("SARVAM_API_KEY")},
                data={"model": "saarika:v2.5", "language_code": "en-IN"},
                files={"file": (filename or "audio.webm", audio, content_type or "audio/webm")}, timeout=60)
            r.raise_for_status(); return r.json().get("transcript", "")
    except Exception as e:
        print("STT error:", e)
    return None

def tts(text: str, lang: str):
    """Returns base64 WAV via Sarvam, or None (frontend then uses browser voice)."""
    if not tts_enabled(): return None
    try:
        r = httpx.post("https://api.sarvam.ai/text-to-speech",
            headers={"api-subscription-key": _env("SARVAM_API_KEY"), "Content-Type": "application/json"},
            json={"inputs": [text[:500]], "target_language_code": "te-IN" if lang.startswith("te") else "en-IN",
                  "speaker": "anushka", "model": "bulbul:v2"}, timeout=40)
        r.raise_for_status(); return r.json()["audios"][0]
    except Exception as e:
        print("TTS error:", e); return None

def pronunciation(target: str, transcript: str):
    """Approximate pronunciation feedback: compares recognised words with the target words."""
    t, s = norm(target).split(), norm(transcript).split()
    heard = set(s)
    words = [{"word": w, "ok": w in heard} for w in t]
    ratio = difflib.SequenceMatcher(None, t, s).ratio() if t else 0
    cov = sum(w["ok"] for w in words) / max(len(t), 1)
    score = round((0.6 * cov + 0.4 * ratio) * 100)
    miss = [w["word"] for w in words if not w["ok"]]
    if not s:
        en, te = "I could not hear you. Speak closer to the microphone.", "మీ గొంతు వినిపించలేదు. మైక్ దగ్గరగా మాట్లాడండి."
    elif score >= 85:
        en, te = "Excellent! Clear and correct.", "అద్భుతం! స్పష్టంగా, సరిగ్గా చెప్పారు."
    elif score >= 60:
        en, te = "Good. Practise these words: " + ", ".join(miss), "బాగుంది. ఈ పదాలను మళ్ళీ సాధన చేయండి: " + ", ".join(miss)
    else:
        en, te = "Listen again and repeat slowly. Difficult words: " + ", ".join(miss), "మళ్ళీ విని, నెమ్మదిగా పలకండి. కష్టమైన పదాలు: " + ", ".join(miss)
    return {"score": score, "words": words, "feedback_en": en, "feedback_te": te}

def revision_tips(day_title, wrong):
    if llm_enabled() and wrong:
        try:
            r = llm_json("You are an English teacher for Telugu speakers. Given the topic and wrong answers, return JSON "
                         "{\"tips\":[3 short revision suggestions, each in English followed by Telugu]}.",
                         json.dumps({"topic": day_title, "wrong": wrong[:6]}, ensure_ascii=False))
            return r.get("tips", [])
        except Exception as e: print("LLM error:", e)
    if not wrong: return ["Great work! Move to the next lesson. / చాలా బాగుంది! తదుపరి పాఠానికి వెళ్ళండి."]
    return [f"Watch the '{day_title}' lessons again. / '{day_title}' పాఠాలు మళ్ళీ చూడండి.",
            "Repeat each wrong word 5 times aloud. / తప్పు పదాలను 5 సార్లు గట్టిగా చెప్పండి.",
            "Do the Practice screen once more. / ప్రాక్టీస్ మళ్ళీ చేయండి."]
