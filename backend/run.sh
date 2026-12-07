#!/bin/bash
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
python3 -m venv venv 2>/dev/null; source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
