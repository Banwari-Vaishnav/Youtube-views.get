import os
from pathlib import Path
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

import db
import config
from browser import launch_manual_login

app = FastAPI(title="100 YouTube Channels Control Center")

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>100 YouTube Channels - Control Center</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background-color: #0f1117; color: #e1e7ec; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        .card { background-color: #1a1e29; border: 1px solid #2a3142; border-radius: 10px; margin-bottom: 20px; }
        .card-header { background-color: #212738; border-bottom: 1px solid #2a3142; font-weight: 600; }
        .badge-ready { background-color: #198754; }
        .badge-needs_login { background-color: #ffc107; color: #000; }
        .badge-paused { background-color: #6c757d; }
        .badge-completed { background-color: #198754; }
        .badge-pending { background-color: #0d6efd; }
        .badge-failed { background-color: #dc3545; }
        .table { color: #d4dbe4; }
        .table-dark { background-color: #1a1e29; --bs-table-bg: #1a1e29; }
        .btn-yt { background-color: #ff0000; color: white; border: none; font-weight: 600; }
        .btn-yt:hover { background-color: #cc0000; color: white; }
        .stat-card { text-align: center; padding: 15px; }
        .stat-val { font-size: 2rem; font-weight: bold; }
    </style>
</head>
<body class="p-4">
    <div class="container-fluid">
        <div class="d-flex justify-content-between align-items-center mb-4">
            <div>
                <h2 class="fw-bold mb-0">📺 100 YouTube Channels Automation Control Center</h2>
                <small class="text-secondary">Architecture: 5 Main Gmail Profiles &bull; 20 Brand Channels Each &bull; Sequential / 2x Concurrency</small>
            </div>
            <div>
                <span class="badge bg-secondary p-2">Status: Operational</span>
            </div>
        </div>

        <!-- Overview Stats -->
        <div class="row g-3 mb-4">
            <div class="col-md-3">
                <div class="card stat-card">
                    <div class="text-secondary">Total Gmail Profiles</div>
                    <div class="stat-val text-primary">{total_profiles}</div>
                    <small class="text-success">{ready_profiles} Ready / Verified</small>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card stat-card">
                    <div class="text-secondary">Total Brand Channels</div>
                    <div class="stat-val text-info">{total_channels}</div>
                    <small class="text-secondary">20 per Gmail account</small>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card stat-card">
                    <div class="text-secondary">Queue Pending</div>
                    <div class="stat-val text-warning">{queue_pending}</div>
                    <small class="text-secondary">Ready for worker pickup</small>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card stat-card">
                    <div class="text-secondary">Completed Uploads</div>
                    <div class="stat-val text-success">{queue_completed}</div>
                    <small class="text-danger">{queue_failed} failed</small>
                </div>
            </div>
        </div>

        <!-- 5 Main Profiles Table -->
        <div class="card mb-4">
            <div class="card-header d-flex justify-content-between align-items-center">
                <span>🔐 5 Main Gmail Profiles</span>
                <small class="text-secondary">Click 'Manual Login' to open visible browser and authenticate once</small>
            </div>
            <div class="card-body p-0 table-responsive">
                <table class="table table-dark table-hover mb-0 align-middle">
                    <thead>
                        <tr>
                            <th>Profile ID</th>
                            <th>Name</th>
                            <th>Email</th>
                            <th>Proxy</th>
                            <th>Channels Owned</th>
                            <th>Login Status</th>
                            <th>Action</th>
                        </tr>
                    </thead>
                    <tbody>
                        {profile_rows}
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Recent Upload Queue -->
        <div class="card">
            <div class="card-header d-flex justify-content-between align-items-center">
                <span>🚀 Upload Queue & Activity (Recent 20)</span>
                <span class="badge bg-primary">Run 'python worker.py' to process</span>
            </div>
            <div class="card-body p-0 table-responsive">
                <table class="table table-dark table-hover mb-0 align-middle">
                    <thead>
                        <tr>
                            <th>Job ID</th>
                            <th>Target Channel</th>
                            <th>Title</th>
                            <th>Visibility</th>
                            <th>Status</th>
                            <th>Result / Video Link</th>
                            <th>Created</th>
                        </tr>
                    </thead>
                    <tbody>
                        {queue_rows}
                    </tbody>
                </table>
            </div>
        </div>
    </div>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
def index():
    profiles = db.get_all_profiles()
    channels = db.get_all_channels()
    queue_summary = db.get_queue_summary()
    
    ready_count = sum(1 for p in profiles if p["status"] == "ready")
    
    # Build Profile Rows
    profile_rows = ""
    for p in profiles:
        p_channels = [c for c in channels if c["profile_id"] == p["id"]]
        badge_class = f"badge-{p['status']}"
        profile_rows += f"""
        <tr>
            <td><code>{p['id']}</code></td>
            <td class="fw-semibold">{p['name']}</td>
            <td>{p['email'] or '<span class="text-muted">Not set</span>'}</td>
            <td><small><code>{p['proxy'] or 'Direct (No Proxy)'}</code></small></td>
            <td><span class="badge bg-secondary">{len(p_channels)} Channels</span></td>
            <td><span class="badge {badge_class}">{p['status'].upper()}</span></td>
            <td>
                <span class="text-secondary"><small>Run: <code>python manage.py login {p['id']}</code></small></span>
            </td>
        </tr>
        """

    # Build Queue Rows
    with db.get_connection() as conn:
        recent_jobs = conn.execute("""
        SELECT q.*, c.name as channel_name 
        FROM upload_queue q
        JOIN channels c ON q.channel_id = c.id
        ORDER BY q.id DESC LIMIT 20
        """).fetchall()

    queue_rows = ""
    if not recent_jobs:
        queue_rows = "<tr><td colspan='7' class='text-center py-4 text-muted'>Queue is currently empty. Add tasks via CLI: <code>python manage.py queue-add</code> or <code>python manage.py queue-csv</code></td></tr>"
    else:
        for j in recent_jobs:
            badge_class = f"badge-{j['status']}"
            link_or_err = j['video_url'] or j['error_message'] or "-"
            if j['video_url']:
                link_or_err = f"<a href='{j['video_url']}' target='_blank' class='text-info'>{j['video_url']}</a>"
            
            queue_rows += f"""
            <tr>
                <td>#{j['id']}</td>
                <td><b>{j['channel_name']}</b> <small class="text-secondary">({j['channel_id']})</small></td>
                <td>{j['title'][:40]}</td>
                <td><span class="badge bg-dark border">{j['visibility']}</span></td>
                <td><span class="badge {badge_class}">{j['status'].upper()}</span></td>
                <td><small>{link_or_err}</small></td>
                <td><small class="text-secondary">{j['created_at'][:19]}</small></td>
            </tr>
            """

    replacements = {
        "{total_profiles}": str(len(profiles)),
        "{ready_profiles}": str(ready_count),
        "{total_channels}": str(len(channels)),
        "{queue_pending}": str(queue_summary["pending"]),
        "{queue_completed}": str(queue_summary["completed"]),
        "{queue_failed}": str(queue_summary["failed"]),
        "{profile_rows}": profile_rows,
        "{queue_rows}": queue_rows,
    }
    html = HTML_TEMPLATE
    for key, val in replacements.items():
        html = html.replace(key, val)
    return HTMLResponse(content=html)

if __name__ == "__main__":
    print("[*] Starting Web Control Center at http://localhost:8000 ...")
    uvicorn.run("web_dashboard:app", host="127.0.0.1", port=8000, reload=False)
