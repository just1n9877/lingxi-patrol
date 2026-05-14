# Lingxi Patrol / 灵犀巡防

Lingxi Patrol is an AI Security Operations Copilot for smart parks.

It combines FastAPI, Next.js, TypeScript, YOLO/DeepSORT, SQLite, Docker, rules, feedback tuning, and optional LLM providers into a runnable smart-park security operations platform.

## Core Highlights

1. **Real Multimodal Alert Analysis**  
   When a vision-capable model is configured, the system sends keyframe images and structured alert evidence to the model for visual risk analysis.

2. **Evidence-grounded Fallback**  
   Without a vision model, the system still generates traceable analysis from keyframes, rules, identity, trajectory, and feedback data.

3. **Agentic Rule Configuration**  
   Natural language rule drafting with human confirmation.

4. **Feedback-driven Alert Tuning**  
   False-positive feedback adjusts alert confirmation thresholds.

## What Runs Today

- Login and backend authentication.
- Dashboard, alerts, cameras, devices, rules, settings, assistant, and video jobs.
- Video upload and RTSP analysis pipeline.
- Rule-triggered alerts with keyframes and trajectory evidence.
- AI alert analysis panel on the alerts page.
- Manual re-analysis through authenticated API.
- Docker Compose deployment path.

## Quick Start

```bash
cp .env.example .env
docker compose up --build
```

Open:

- Frontend: <http://127.0.0.1:3000>
- Backend docs: <http://127.0.0.1:8000/docs>
- Health check: <http://127.0.0.1:8000/health>

Local demo accounts only:

| User | Password | Role |
| --- | --- | --- |
| `admin` | `admin123` | admin |
| `guard` | `guard123` | guard |

## Multimodal Configuration

No key is required for the default evidence-only analysis.

For Ark / Doubao vision:

```env
AI_ANALYSIS_MODE=auto
AI_PROVIDER=auto
ARK_API_KEY=
ARK_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
ARK_VISION_MODEL=
MULTIMODAL_ENABLE=true
```

For an OpenAI-compatible vision endpoint:

```env
OPENAI_COMPATIBLE_API_KEY=
OPENAI_COMPATIBLE_BASE_URL=
OPENAI_COMPATIBLE_VISION_MODEL=
```

`DEEPSEEK_API_KEY` is treated as text-only capability unless a real image-capable provider is implemented. It is not labeled as multimodal.

Provider status:

```bash
GET /ai/providers/status
```

Alert analysis:

```bash
GET  /alerts/{alert_id}/analysis
POST /alerts/{alert_id}/analysis/run
```

The same new analysis endpoints are also exposed under `/api/...`.

## Model Weights

Do not commit model weights. Put YOLO weights in `models/` after checkout, for example:

```text
models/yolov10s.pt
```

The repository ignore rules exclude `*.pt`, `*.pth`, `*.onnx`, and generated media.

## Development

Backend:

```bash
python -m pip install -r backend/requirements.txt
$env:PYTHONPATH="backend;."
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Frontend:

```bash
cd frontend
copy .env.example .env.local
npm install
npm run dev
```

Verification:

```bash
python -m pytest tests
cd frontend
npm run lint
npm run ts-check
npm run build
cd ..
docker compose config
```

## Security Notice

The default accounts and default JWT secret are for local demo only. Before production or customer trial:

- Change `JWT_SECRET`.
- Change default passwords.
- Configure explicit `CORS_ORIGINS`; do not use `*`.
- Keep model API keys only in backend environment variables.
- Do not expose secrets through `NEXT_PUBLIC_*`.
- Clean demo data, generated frames, videos, face images, outputs, databases, and model weights from Git tracking.

See [docs/production_checklist.md](docs/production_checklist.md).

## Documentation

- [Multimodal Alert Analysis](docs/multimodal_analysis.md)
- [Production Checklist](docs/production_checklist.md)
- [Testing](TESTING.md)
