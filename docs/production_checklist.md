# Production Checklist

Before customer trial or public deployment:

- Change `JWT_SECRET`.
- Change all default passwords; `admin/admin123` and `guard/guard123` are local demo accounts only.
- Configure `CORS_ORIGINS` to explicit production domains. Do not use `*`.
- Configure model API keys only in backend environment variables.
- Confirm no API key appears in frontend `.env`, logs, README, or database.
- Put YOLO weights in `models/` after deployment; do not commit weights to Git.
- Clean demo data from SQLite and `storage/`.
- Disable debug/reload process managers in production.
- Confirm logs do not print request headers, API keys, JWTs, or local absolute media paths.
- Run `docker compose config`.
- Verify Docker image build in a clean checkout.
- Configure database backup and restore procedures.
- Set file permissions for `storage/`, `database/`, and uploaded video directories.
- Remove generated outputs, large videos, real face images, and real surveillance frames from Git tracking.
- Confirm `/ai/providers/status` returns booleans only.
- Run backend tests and frontend lint/type/build before release.
