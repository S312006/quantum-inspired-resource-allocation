from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
import asyncio
import json
import random
from datetime import datetime
from typing import Dict, List
import numpy as np

app = FastAPI(title="Project Quantum AI Cluster")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────
# VIDEOS
# ─────────────────────────────────────────────
VIDEOS = [
    {"id": "VID-001", "title": "Premier League", "thumbnail": "⚽"},
    {"id": "VID-002", "title": "Quantum Lecture", "thumbnail": "⚛"},
    {"id": "VID-003", "title": "Tamil News", "thumbnail": "📺"},
    {"id": "VID-004", "title": "IPL Highlights", "thumbnail": "🏏"},
    {"id": "VID-005", "title": "Tech Decoded", "thumbnail": "💻"},
    {"id": "VID-006", "title": "Live Concert", "thumbnail": "🎵"},
    {"id": "VID-007", "title": "Data Science", "thumbnail": "📊"},
    {"id": "VID-008", "title": "Breaking News", "thumbnail": "📰"},
]

# ─────────────────────────────────────────────
# CLUSTER NODES
# ─────────────────────────────────────────────
nodes: Dict[str, dict] = {
    f"QN-{i:02d}": {"id": f"QN-{i:02d}", "viewers": 0, "load": 0, "capacity": 3, "status": "ok"}
    for i in range(1, 10)
}

video_viewers: Dict[str, Dict[str, set]] = {v["id"]: {n: set() for n in nodes} for v in VIDEOS}
active_viewers: Dict[str, tuple] = {}  # viewer -> (video, node)
admin_connections: List[WebSocket] = []
viewer_connections: Dict[str, WebSocket] = {}
ai_log: List[dict] = []
alloc_count = 0
last_state = None

# ─────────────────────────────────────────────
# FIXED VIDEO TO NODE MAP
# ─────────────────────────────────────────────
video_to_node = {
    "VID-001": "QN-01",
    "VID-002": "QN-02",
    "VID-003": "QN-03",
    "VID-004": "QN-04",
    "VID-005": "QN-05",
    "VID-006": "QN-06",
    "VID-007": "QN-07",
    "VID-008": "QN-08",
}

# ─────────────────────────────────────────────
# TIME UTILITY
# ─────────────────────────────────────────────
def ts():
    return datetime.now().strftime("%H:%M:%S")

# ─────────────────────────────────────────────
# NODE LOAD
# ─────────────────────────────────────────────
def compute_load():
    for n in nodes.values():
        n["viewers"] = 0
    for vid, node_map in video_viewers.items():
        for node, viewers in node_map.items():
            nodes[node]["viewers"] += len(viewers)
    for n in nodes.values():
        n["load"] = round((n["viewers"] / n["capacity"]) * 100)
        n["load_display"] = max(n["load"], 1)
        if n["viewers"] > n["capacity"]:
            n["status"] = "critical"
        elif n["viewers"] > n["capacity"] - 1:
            n["status"] = "warning"
        else:
            n["status"] = "ok"
    overloaded = [n["id"] for n in nodes.values() if n["viewers"] > n["capacity"]]
    return overloaded

# ─────────────────────────────────────────────
# RL AGENT (Grover-inspired)
# ─────────────────────────────────────────────
class RLAgent:
    def __init__(self):
        self.q = {}
        self.alpha = 0.1
        self.gamma = 0.9
        self.epsilon = 0.2

    def state(self):
        return tuple(n["load"] // 10 for n in nodes.values())

    def choose_action(self):
        # Grover oracle: nodes under capacity are "good"
        good_nodes = [n["id"] for n in nodes.values() if n["viewers"] < n["capacity"]]
        if good_nodes:
            return random.choice(good_nodes)
        # fallback: node with minimal overflow
        return min(nodes.values(), key=lambda n: n["viewers"] - n["capacity"])["id"]

    def reward(self, chosen_node):
        if nodes[chosen_node]["viewers"] <= nodes[chosen_node]["capacity"]:
            return 1
        return -1

    def learn(self, state, action, reward, next_state):
        if state not in self.q:
            self.q[state] = {}
        if action not in self.q[state]:
            self.q[state][action] = 0
        future = max(self.q[next_state].values()) if next_state in self.q and self.q[next_state] else 0
        self.q[state][action] += self.alpha * (reward + self.gamma * future - self.q[state][action])

agent = RLAgent()

# ─────────────────────────────────────────────
# AI REBALANCE: only move excess viewers
# ─────────────────────────────────────────────
async def ai_rebalance():
    global alloc_count
    overloaded_nodes = compute_load()
    if not overloaded_nodes:
        reward = 0
        ai_log.insert(0, {"time": ts(), "type": "ai", "msg": f"No overload — reward {reward}"})
        await broadcast_admin(force=True)
        return

    for overload_node in overloaded_nodes:
        for vid, node_map in video_viewers.items():
            current_viewers = node_map[overload_node]
            if len(current_viewers) <= nodes[overload_node]["capacity"]:
                continue
            excess = len(current_viewers) - nodes[overload_node]["capacity"]
            excess_viewers = set(list(current_viewers)[:excess])

            # Grover AI chooses target node
            target_node = agent.choose_action()

            node_map[overload_node] -= excess_viewers
            node_map[target_node] |= excess_viewers
            alloc_count += len(excess_viewers)

            reward = agent.reward(target_node)
            state = agent.state()
            next_state = agent.state()
            agent.learn(state, target_node, reward, next_state)

            ai_log.insert(0, {
                "time": ts(),
                "type": "ai",
                "msg": f"Video {vid} offloaded {len(excess_viewers)} viewer(s) {overload_node} → {target_node} | reward {reward}"
            })
            await broadcast_admin(force=True)

# ─────────────────────────────────────────────
# BUILD STATE
# ─────────────────────────────────────────────
def build_state():
    compute_load()
    total_viewers = sum(len(v) for node_map in video_viewers.values() for v in node_map.values())
    active_nodes_count = sum(1 for n in nodes.values() if n["viewers"] > 0)
    videos_state = []
    for vid, node_map in video_viewers.items():
        nodes_info = [{"node": n, "viewers": len(vs)} for n, vs in node_map.items() if vs]
        videos_state.append({
            "id": vid,
            "title": next(v["title"] for v in VIDEOS if v["id"]==vid),
            "thumbnail": next(v["thumbnail"] for v in VIDEOS if v["id"]==vid),
            "nodes": nodes_info
        })
    return {
        "ts": ts(),
        "metrics": {"total_viewers": total_viewers, "allocations": alloc_count, "active_nodes": active_nodes_count},
        "nodes": list(nodes.values()),
        "videos": videos_state,
        "log": ai_log[:15]
    }

# ─────────────────────────────────────────────
# BROADCAST TO ADMIN
# ─────────────────────────────────────────────
async def broadcast_admin(force=False):
    global last_state
    state = json.dumps(build_state())
    if not force and state == last_state:
        return
    last_state = state
    dead = []
    for ws in admin_connections:
        try:
            await ws.send_text(state)
        except:
            dead.append(ws)
    for d in dead:
        admin_connections.remove(d)

# ─────────────────────────────────────────────
# ADMIN WEBSOCKET
# ─────────────────────────────────────────────
@app.websocket("/ws/admin")
async def admin(ws: WebSocket):
    await ws.accept()
    admin_connections.append(ws)
    await ws.send_text(json.dumps(build_state()))
    try:
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)
            if msg.get("action") == "rebalance":
                await ai_rebalance()
    except WebSocketDisconnect:
        admin_connections.remove(ws)

# ─────────────────────────────────────────────
# VIEWER WEBSOCKET
# ─────────────────────────────────────────────
@app.websocket("/ws/viewer/{viewer}/{video}")
async def viewer(ws: WebSocket, viewer: str, video: str):
    await ws.accept()
    viewer_connections[viewer] = ws

    # fixed node per video
    assigned_node = video_to_node.get(video, random.choice(list(nodes.keys())))
    video_viewers[video][assigned_node].add(viewer)
    active_viewers[viewer] = (video, assigned_node)

    await broadcast_admin(force=True)
    if compute_load():
        await ai_rebalance()

    try:
        while True:
            await asyncio.sleep(3)
            node = active_viewers[viewer][1]
            load = nodes[node]["load_display"]
            await ws.send_text(json.dumps({
                "node": node,
                "load": load,
                "viewers": len(video_viewers[video][node])
            }))
            await broadcast_admin(force=True)
    except WebSocketDisconnect:
        vid, node = active_viewers.get(viewer, (None, None))
        if vid and node:
            video_viewers[vid][node].discard(viewer)
        viewer_connections.pop(viewer, None)
        active_viewers.pop(viewer, None)
        await broadcast_admin(force=True)

# ─────────────────────────────────────────────
# VIEWER SPIKE SIMULATION
# ─────────────────────────────────────────────
@app.post("/api/spike/{video}")
async def spike(video: str):
    for i in range(300):
        fake = f"bot{i}"
        assigned_node = video_to_node.get(video, random.choice(list(nodes.keys())))
        video_viewers[video][assigned_node].add(fake)
    ai_log.insert(0, {"time": ts(), "type": "warn", "msg": f"Viewer spike on {video}"})
    await ai_rebalance()
    return {"ok": True}

# ─────────────────────────────────────────────
# API ENDPOINTS
# ─────────────────────────────────────────────
@app.get("/api/videos")
async def get_videos():
    result = []
    for vid, node_map in video_viewers.items():
        nodes_info = [{"node": n, "viewers": len(vs)} for n, vs in node_map.items()]
        result.append({
            "id": vid,
            "title": next(v["title"] for v in VIDEOS if v["id"]==vid),
            "thumbnail": next(v["thumbnail"] for v in VIDEOS if v["id"]==vid),
            "nodes": nodes_info
        })
    return result

@app.get("/api/nodes")
async def get_nodes():
    compute_load()
    return list(nodes.values())

@app.get("/api/viewers")
async def get_viewers():
    return {v: {"video": vid, "node": node} for v, (vid, node) in active_viewers.items()}

# ─────────────────────────────────────────────
# AI BACKGROUND LOOP
# ─────────────────────────────────────────────
async def ai_loop():
    while True:
        await asyncio.sleep(6)
        await ai_rebalance()

@app.on_event("startup")
async def startup():
    asyncio.create_task(ai_loop())

# ─────────────────────────────────────────────
# FRONTEND ROUTES
# ─────────────────────────────────────────────
@app.get("/")
async def viewer_page():
    with open("viewer.html", "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())

@app.get("/admin")
async def admin_page():
    with open("admin.html", "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())
