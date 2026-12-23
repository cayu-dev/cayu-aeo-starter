"""GENERATED. Routes the web app reads, under /app, next to the Agent's own. Each module's `router`
is usable on its own; `integrations/http/__init__.py` includes the ones this Agent shows.

- `GET /app/whoami`: who is signed in and what their role allows (`whoami`);
- `GET /app/task-runs`: the Agent's Cayu tasks, one row per run (`task_runs`);
- `/app/task-series`: its schedules, and pausing and resuming them (`task_series`).
"""
