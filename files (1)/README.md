# 🔬 Project Quantum — AI Resource Allocation

Full-stack video streaming resource manager with AI-powered node allocation.

## Project Structure

```
quantum/
├── backend/
│   ├── main.py          ← FastAPI server (REST + WebSocket + AI engine)
│   └── requirements.txt
└── frontend/
    ├── viewer.html      ← Viewer page (click video → join stream)
    └── admin.html       ← Admin dashboard (monitor nodes, AI log, load chart)
```

## How It Works

```
Viewer clicks video
       ↓
WebSocket /ws/viewer/{id}/{video_id}  ← joins node
       ↓
Backend tracks viewer session → updates node load
       ↓
If node load ≥ 85% → AI Allocation Engine triggers
       ↓
Quantum Optimizer finds best node → moves video stream
       ↓
Admin Dashboard gets instant update via /ws/admin
```

## Quick Start

### 1. Install dependencies

```bash
cd quantum/backend
pip install -r requirements.txt
```

### 2. Start the backend

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Open in browser

| Page | URL |
|------|-----|
| 🎬 Viewer (watch videos) | http://localhost:8000/ |
| ⬡ Admin Monitor | http://localhost:8000/admin |

Open **multiple viewer tabs** to simulate viewers joining — watch the admin
dashboard update in real-time as load increases and AI rebalances!

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/videos` | List all videos + viewer counts |
| GET | `/api/state` | Full cluster state (nodes, metrics, log) |
| POST | `/api/admin/rebalance` | Trigger manual AI rebalance |
| POST | `/api/admin/spike/{video_id}` | Simulate 300-viewer spike |
| POST | `/api/admin/clear_spike/{video_id}` | Clear spike |
| WS | `/ws/viewer/{id}/{video_id}` | Viewer WebSocket |
| WS | `/ws/admin` | Admin real-time WebSocket |

## AI Allocation Logic

1. **Join event** → compute all node loads
2. **If any node ≥ 85% load** → find heaviest video on that node
3. **Move video** to least-loaded node
4. **Log decision** → broadcast to all admin dashboards
5. **Quantum layer** — simulates Grover's search across 2^12 allocation states

## Simulate Real Load

1. Open `http://localhost:8000/` in 10+ browser tabs
2. Click different videos in each tab
3. Watch `http://localhost:8000/admin` — nodes fill up, AI rebalances
4. Use "⚠ SPIKE" button in admin to trigger sudden 300-viewer burst
5. Watch AI detect and rebalance within seconds
