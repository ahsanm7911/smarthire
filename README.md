# SmartHire: Intelligent AI Interview Simulator

AI-powered mock interview platform (NUML Software Engineering FYP). Built module by module.

**Branches:** `main` is the Semester 7 deliverable (Modules 1–4) and stays frozen. Modules 5–8 (Semester 8) are
developed on `semester-8`.

| # | Module | Status |
|---|--------|--------|
| 1 | User Authentication & Profile | ✅ Done |
| 2 | Resume Analysis | ✅ Done |
| 3 | AI Question Generator (kie.ai) | ✅ Done |
| 4 | Voice Interaction (TTS + Whisper) | ✅ Done (Semester 7, `main`) |
| 5 | Facial Expression Analysis (MediaPipe + DeepFace) | 🔍 Ready for review (`semester-8`) |
| 6 | Confidence Scoring Engine | — |
| 7 | Feedback Report Generator | — |
| 8 | Admin Panel | — |

**Stack:** FastAPI (Python 3.12, uv) · MongoDB · React (Vite) + Tailwind · local/S3 file storage ·
kie.ai LLM · local Whisper (faster-whisper) for speech-to-text.

## Prerequisites
- [uv](https://docs.astral.sh/uv/) and Node.js 20+
- MongoDB: either a free [MongoDB Atlas](https://www.mongodb.com/atlas) cluster or a local `mongod`

## Quick start
```bash
./start        # installs missing deps, starts backend + frontend; Ctrl+C stops both
```
Then open http://localhost:5173 (API docs: http://localhost:8000/docs).

## Backend
```bash
cd backend
cp .env.example .env        # set MONGODB_URI and a random JWT_SECRET
uv sync
uv run uvicorn app.main:app --reload --port 8000
```
- API docs (Swagger): http://localhost:8000/docs
- Create an admin: `uv run python -m app.scripts.create_admin admin@example.com "Admin Name"`
- Speech-to-text runs locally. The Whisper model (~0.5 GB on CPU, ~1.6 GB on GPU) downloads on the first start;
  check it with `uv run python -m app.scripts.stt_check`.
- Set `KIE_API_KEY` in `.env` for AI-generated questions. Without it (or when kie.ai is down) interviews use the
  built-in question bank, which is seeded automatically on startup. `LLM_PROVIDER=fake` gives offline canned replies.

### Tests
```bash
cd backend
uv run pytest
```
Tests start a throwaway MongoDB automatically (via `pymongo-inmemory`, which downloads `mongod` the first time).
To use your own server instead: `MONGODB_URI_TEST=mongodb://... uv run pytest`.

## Frontend
```bash
cd frontend
npm install
npm run dev                 # http://localhost:5173 (proxies /api to :8000)
```

## Module 1: what's included
- Register / login / logout, JWT access tokens (15 min, kept in memory) plus rotating refresh tokens
  (httpOnly SameSite=strict cookie, stored hashed in Mongo, reuse detection revokes all sessions)
- bcrypt password hashing, password policy, normalised emails, generic login errors with
  constant-time handling, rate limiting on auth endpoints, security headers, strict CORS
- Profile: name, phone, field of interest, experience level, preferred language (English/Urdu)
- Change password (signs out every device)
- Resume upload (PDF/DOCX, max 5 MB, magic-byte validation, UUID storage keys), list, download, delete;
  the newest upload is the "active" resume that Module 2 will analyse
- `require_role("admin")` dependency ready for the Admin Panel

### API (`/api/v1`)
| Method | Path | |
|---|---|---|
| POST | `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout` | auth |
| GET/PATCH | `/users/me` | profile |
| POST | `/users/me/password` | change password |
| GET/POST | `/resumes` | list / upload |
| GET | `/resumes/{id}/file` | download |
| DELETE | `/resumes/{id}` | delete |
| GET | `/health` | liveness + DB check |

## Module 3: what's included
- Interview setup: type (HR / technical / behavioural / mixed), 3–15 questions, English or Urdu (Urdu script,
  technical terms kept in English), fixed or adaptive difficulty with a starting level
- Planning: categories are laid out in code (HR warm-up first, technical slots rotate across the candidate's
  domains), then kie.ai writes one question per slot, personalised from the analysed resume (skills, projects,
  experience). Without a resume, the profile's field of interest is used
- Adaptive turns: after each answer the model rates it 1–5, writes the next question at three difficulty levels,
  and the difficulty state machine picks one. A follow-up is asked only for answers rated 3 or lower (at most 3 per
  interview); good answers move straight on. The engine enforces this rule even when the model doesn't
- Reliability: replies are validated against a schema with one repair round-trip; timeouts, 5xx, 429 and empty
  replies are retried with backoff inside a 60 s budget (`LLM_TIMEOUT_S`, `LLM_BUDGET_S`, `LLM_RETRIES`). If
  planning fails, the interview uses the curated question bank (129 questions, each in English and Urdu); if a turn fails, the next
  planned question is used, so an interview never stalls on the LLM
- Safety: resume text and answers are passed to the model as delimited data blocks the prompt says never to
  follow; questions are limited to job-interview topics
- Generated questions are saved to the bank, and LLM calls, credits and latency are recorded on each interview
- Evaluation: `uv run python -m eval.questions --provider kie --n 5` (latest results in
  `backend/eval/questions_report.md`; `--provider fake` runs offline)

### API (`/api/v1`)
| Method | Path | |
|---|---|---|
| GET/PUT | `/resumes/{id}/profile`, POST `/resumes/{id}/reparse` | resume analysis (Module 2) |
| GET | `/users/me/candidate-profile` | profile used for personalisation |
| POST/GET | `/interviews` | start / list |
| GET | `/interviews/active`, `/interviews/{id}`, `/interviews/{id}/questions` | session state |
| POST | `/interviews/{id}/answers` | answer or skip the current question |
| POST | `/interviews/{id}/end` | end early |

## Module 4: what's included
- **The interviewer speaks**: each question is read aloud with the browser's Web Speech API (free, no server cost),
  with Replay and a Read-aloud on/off toggle. Urdu uses a browser Urdu voice when one exists (Microsoft Edge has
  them; Chrome on Linux/Windows usually doesn't). Without a browser voice, the server voice (**ElevenLabs**,
  `eleven_v4_turbo`, set `ELEVENLABS_API_KEY` + `ELEVENLABS_VOICE_ID`/`VOICE_ID`) reads the question instead; audio
  is cached in storage (`tts/`) so replays cost no credits. With neither, questions are shown as text with a note.
  Free ElevenLabs plans can only use the built-in (premade) voices over the API: if the chosen voice gets HTTP 402,
  the server switches to `ELEVENLABS_FALLBACK_VOICE_ID` (premade "Daniel" by default) automatically
- **The candidate speaks**: Speak / Type toggle (typing is always available). Recording shows a timer and a live
  microphone level, stops automatically at 3 minutes, and the candidate reviews and can correct the transcript
  before submitting. Up to 3 takes per question; only the submitted take's recording is kept
- **Whisper, locally** (`faster-whisper`): recordings are validated by magic bytes, size and duration (decoding stops
  at the limit), checked for silence, and transcribed in a worker thread in the interview language. A disfluent
  prompt keeps fillers ("um", "uh") that Whisper would otherwise silently remove
- **Speech metrics per answer** (`app/speech/metrics.py`, every threshold in one place): fillers (hesitations and
  verbal fillers, English and Urdu, with context rules so "I like Python" or "اس کا مطلب" don't count), repetitions,
  pace (words per minute over the speaking span), pauses and long pauses (≥ 2 s), vocabulary richness (MATTR),
  clarity (Whisper's word confidence, a pronunciation proxy) and a 0–100 **fluency score**. Shown in the transcript
  after the interview, with a session summary (`speech_summary`, the hand-off to Module 6)
- **Transcript correction rate**: the WER between Whisper's transcript and the one the candidate submitted, a
  real-usage accuracy estimate per answer and per session
- Recordings are stored with the existing local/S3 storage, playable by their owner, and deleted with the interview
  (new **Delete** button on the Interviews page)
- Setup page: **Check your speaker & microphone** (spoken sample, 5-second test recording with playback)

### Running on CPU or GPU
Everything is automatic with the default `auto` settings:

| | Device | Model | Precision | Beam |
|---|---|---|---|---|
| No NVIDIA GPU (this laptop) | cpu | small | int8 | 1 |
| NVIDIA GPU (e.g. RTX 2060) | cuda | large-v3-turbo | float16 | 5 |

On the GPU machine (NVIDIA driver with CUDA 12 support):
```bash
cd backend
uv sync --extra gpu                 # cuBLAS + cuDNN 9 wheels; ./start does this when nvidia-smi is present
uv run python -m app.scripts.stt_check   # should print: cuda / large-v3-turbo / float16
```
`./start` also adds those libraries to `LD_LIBRARY_PATH` (Linux). On **Windows**, either install CUDA 12 + cuDNN 9
system-wide or add the `nvidia/cublas/bin` and `nvidia/cudnn/bin` folders under `backend/.venv/Lib/site-packages`
to `PATH`. If the GPU can't be used, the backend logs why and falls back to CPU rather than failing. Every choice
can be overridden in `.env` (`WHISPER_MODEL`, `WHISPER_DEVICE`, `WHISPER_COMPUTE_TYPE`, `WHISPER_BEAM_SIZE`);
`STT_PROVIDER=none` turns spoken answers off.

### Evaluation
```bash
uv run python -m eval.speech fetch   # once: 50 English + 50 Urdu FLEURS clips
uv run python -m eval.speech run     # WER, speed and filler detection → eval/speech_report.md
```
Run it on each machine; the report keeps one row per device/model. For conversational WER and filler detection,
put your own recordings in `eval/speech_real/en|ur/` with a same-named `.txt` reference that includes the fillers
you said. Tests that load the real model: `RUN_WHISPER_TESTS=1 uv run pytest -k real`.

### API (`/api/v1`)
| Method | Path | |
|---|---|---|
| GET | `/interviews/speech-config` | voice answers enabled? recording limits; `tts`: server voice available? |
| GET | `/interviews/{id}/questions/{idx}/tts` | a question read aloud by the server voice (`audio/mpeg`) |
| GET | `/interviews/tts-sample?language=en\|ur` | greeting for the speaker check |
| POST | `/interviews/{id}/questions/{idx}/speech` | upload a recording (multipart `audio`) → transcript to review |
| POST | `/interviews/{id}/answers` | now also takes `speech_take_id` for spoken answers |
| GET | `/interviews/{id}/questions/{idx}/audio` | play back a submitted answer |
| DELETE | `/interviews/{id}` | delete an interview and its recordings |

## Module 5: what's included
- **Hybrid facial analysis.** The browser runs **MediaPipe Face Landmarker** (`@mediapipe/tasks-vision`, self-hosted
  in `frontend/public/vision/`, fetched by `npm run dev`/`build`) on every frame, capped at ~30 fps. Per frame it
  measures face presence, head pose, iris position, blinks (blendshapes with hysteresis), facial tension (brow
  lowering + lip pressing) and head motion
- **Eye contact**: head and eyes within a tolerance of a calibrated "looking at the camera" pose. The calibration is
  a 3-second step in the setup page's camera check and is remembered in the browser
- **7 emotions on the server**: every ~2 s the browser sends one window of numbers plus up to 4 small face crops
  (96×96 JPEG). FastAPI decodes them with **OpenCV** and classifies them with **DeepFace** (angry, disgust, fear,
  happy, sad, surprise, neutral, `detector_backend="skip"` because MediaPipe already found the face)
- **Stress estimate (0–100)**: a transparent weighted heuristic (`app/vision/metrics.py`) of negative-expression
  share, blink-rate elevation over a ~17/min baseline, facial tension and head jitter. Labelled as an estimate, not a
  clinical measure
- **Privacy**: opt-in per interview ("Analyse my facial expressions" at setup, `config.camera`). No video or images
  are stored; crops are classified in memory and only the numbers are kept (`vision_windows`, deleted with the
  interview). The candidate can turn the camera off during the interview
- **During the interview**: a small self-view with a face-detected dot, and gentle nudges ("Try to look at the
  camera" when eye contact is under 40% over 10 s; "We can't see your face"), at most one every 20 s
- **After the interview**: per-answer eye contact, stress estimate, main expression, blink rate and an emotion
  bar, plus a session summary with a per-question eye-contact/stress chart (`vision_summary`, input to Module 6)
- Settings: `VISION_PROVIDER=deepface|fake|none`, `VISION_PRELOAD`, `VISION_CONCURRENCY`, `VISION_MAX_CROPS`. The
  DeepFace emotion weights download to `~/.deepface` on first start
- Evaluation: `uv run python -m eval.vision` (server latency/throughput; `--images DIR` adds accuracy on labelled
  faces). Browser fps is recorded with every interview (`avg_fps`)

### API (`/api/v1`)
| Method | Path | |
|---|---|---|
| POST | `/interviews/{id}/questions/{idx}/vision` | ~2 s window of webcam metrics + face crops for the current question |
| GET | `/interviews/speech-config` | now also `vision`: facial analysis available? |
