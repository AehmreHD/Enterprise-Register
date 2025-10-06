# app.py
from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3, os, hashlib, zipfile, time
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import timedelta

app = Flask(__name__)
app.secret_key = "SuperSecretKey123"  # ändere in Produktion!
app.permanent_session_lifetime = timedelta(hours=2)

UPLOAD_ROOT = os.path.join("static", "evidence")  # we store per-entry folders here
os.makedirs(UPLOAD_ROOT, exist_ok=True)
app.config["UPLOAD_ROOT"] = UPLOAD_ROOT

def get_db():
    conn = sqlite3.connect("users.db")
    conn.row_factory = sqlite3.Row
    return conn

# --- login routes (behalten wie vorher) ---
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = data.get("username")
    password = data.get("password")
    if not username or not password:
        return "Please fill in all fields", 400
    if len(password) < 8:
        return "Password too short (min. 8 characters)", 400

    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE username = ?", (username,))
    user = cur.fetchone()
    if user:
        if check_password_hash(user["password_hash"], password):
            session["username"] = username
            conn.close()
            return f"✅ Welcome back, {username}!"
        else:
            conn.close()
            return "❌ Incorrect password", 401
    else:
        password_hash = generate_password_hash(password)
        cur.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", (username, password_hash))
        conn.commit(); conn.close()
        session["username"] = username
        return f"🆕 Account created for {username}!"

@app.route("/logout")
def logout():
    session.pop("username", None)
    return redirect(url_for("index"))

# --- start / list entries ---
@app.route("/start")
def start():
    username = session.get("username")
    if not username:
        return redirect(url_for("index"))
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM projects ORDER BY id DESC")
    projects = cur.fetchall()
    conn.close()
    return render_template("start.html", projects=projects, username=username)

# --- helper: create zip and hash ---
def make_zip_and_hash(folder_path, zip_path):
    # create zip from files in folder_path
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(folder_path):
            for f in files:
                full = os.path.join(root, f)
                arcname = os.path.relpath(full, folder_path)
                z.write(full, arcname)
    # compute sha256
    sha256 = hashlib.sha256()
    with open(zip_path, "rb") as fh:
        for chunk in iter(lambda: fh.read(4096), b""):
            sha256.update(chunk)
    return sha256.hexdigest()

# --- add entry with multiple files ---
@app.route("/add_project", methods=["POST"])
def add_project():
    username = session.get("username")
    if not username:
        return redirect(url_for("index"))

    # form fields
    name = request.form.get("project_name")
    player_username = request.form.get("player_username")
    user_id = request.form.get("user_id")
    place_id = request.form.get("place_id")
    active_utc = request.form.get("active_utc")
    duration = request.form.get("duration_minutes")
    suspicious_behavior = request.form.get("suspicious_behavior")
    affected_systems = request.form.get("affected_systems")
    actions_taken = request.form.get("actions_taken")
    reporter = request.form.get("reporter")
    notes = request.form.get("notes")

    # create a folder for this entry: use timestamp to avoid collisions
    ts = int(time.time())
    safe_name = secure_filename(name)[:50] or "entry"
    entry_folder = os.path.join(app.config["UPLOAD_ROOT"], f"{safe_name}_{ts}")
    os.makedirs(entry_folder, exist_ok=True)

    # handle multiple file inputs: 'evidence' can be multiple
    files = request.files.getlist("evidence")
    for f in files:
        if f and f.filename:
            filename = secure_filename(f.filename)
            save_path = os.path.join(entry_folder, filename)
            f.save(save_path)

    # create zip of folder if it contains files
    evidence_zip_path = None
    evidence_hash = None
    # only if folder not empty
    if any(os.scandir(entry_folder)):
        zip_filename = f"{safe_name}_{ts}.zip"
        zip_path = os.path.join(app.config["UPLOAD_ROOT"], zip_filename)
        evidence_hash = make_zip_and_hash(entry_folder, zip_path)
        # store public path (served from /static/evidence/)
        evidence_zip_path = f"/static/evidence/{zip_filename}"
    else:
        # no files, remove empty folder
        try:
            os.rmdir(entry_folder)
        except Exception:
            pass

    # convert duration to int safe
    try:
        dur_int = int(duration) if duration else None
    except:
        dur_int = None

    conn = get_db(); cur = conn.cursor()
    cur.execute("""
        INSERT INTO projects (
            name, user_id, username, place_id, active_utc, duration_minutes,
            suspicious_behavior, affected_systems, actions_taken, reporter, notes,
            evidence_zip, evidence_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        name, user_id, player_username, place_id, active_utc, dur_int,
        suspicious_behavior, affected_systems, actions_taken, reporter, notes,
        evidence_zip_path, evidence_hash
    ))
    conn.commit()
    conn.close()
    return redirect(url_for("start"))

# --- edit route (simpler: you can update fields and optionally upload new evidence) ---
@app.route("/edit/<int:project_id>", methods=["GET", "POST"])
def edit_project(project_id):
    username = session.get("username")
    if not username:
        return redirect(url_for("index"))

    conn = get_db(); cur = conn.cursor()
    if request.method == "POST":
        # update fields
        name = request.form.get("project_name")
        player_username = request.form.get("player_username")
        user_id = request.form.get("user_id")
        place_id = request.form.get("place_id")
        active_utc = request.form.get("active_utc")
        duration = request.form.get("duration_minutes")
        suspicious_behavior = request.form.get("suspicious_behavior")
        affected_systems = request.form.get("affected_systems")
        actions_taken = request.form.get("actions_taken")
        reporter = request.form.get("reporter")
        notes = request.form.get("notes")

        # optionally accept files and replace evidence zip
        files = request.files.getlist("evidence")
        if files and any(f.filename for f in files):
            # create new folder/zip similar to add_project
            ts = int(time.time())
            safe_name = secure_filename(name)[:50] or "entry"
            entry_folder = os.path.join(app.config["UPLOAD_ROOT"], f"{safe_name}_{ts}")
            os.makedirs(entry_folder, exist_ok=True)
            for f in files:
                if f and f.filename:
                    filename = secure_filename(f.filename)
                    f.save(os.path.join(entry_folder, filename))
            zip_filename = f"{safe_name}_{ts}.zip"
            zip_path = os.path.join(app.config["UPLOAD_ROOT"], zip_filename)
            evidence_hash = make_zip_and_hash(entry_folder, zip_path)
            evidence_zip_path = f"/static/evidence/{zip_filename}"
            cur.execute("""
                UPDATE projects SET
                name=?, user_id=?, username=?, place_id=?, active_utc=?, duration_minutes=?,
                suspicious_behavior=?, affected_systems=?, actions_taken=?, reporter=?, notes=?,
                evidence_zip=?, evidence_hash=?
                WHERE id=?
            """, (
                name, user_id, player_username, place_id, active_utc, int(duration) if duration else None,
                suspicious_behavior, affected_systems, actions_taken, reporter, notes,
                evidence_zip_path, evidence_hash, project_id
            ))
        else:
            cur.execute("""
                UPDATE projects SET
                name=?, user_id=?, username=?, place_id=?, active_utc=?, duration_minutes=?,
                suspicious_behavior=?, affected_systems=?, actions_taken=?, reporter=?, notes=?
                WHERE id=?
            """, (
                name, user_id, player_username, place_id, active_utc, int(duration) if duration else None,
                suspicious_behavior, affected_systems, actions_taken, reporter, notes, project_id
            ))

        conn.commit()
        conn.close()
        return redirect(url_for("start"))

    cur.execute("SELECT * FROM projects WHERE id=?", (project_id,))
    project = cur.fetchone()
    conn.close()
    return render_template("edit_project.html", project=project, username=username)

# --- delete ---
@app.route("/delete/<int:project_id>")
def delete_project(project_id):
    username = session.get("username")
    if not username:
        return redirect(url_for("index"))

    # optionally remove evidence zip file
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT evidence_zip FROM projects WHERE id=?", (project_id,))
    row = cur.fetchone()
    if row and row["evidence_zip"]:
        # path like /static/evidence/xxx.zip -> remove file
        filename = os.path.basename(row["evidence_zip"])
        filepath = os.path.join(app.config["UPLOAD_ROOT"], filename)
        try:
            os.remove(filepath)
        except FileNotFoundError:
            pass

    cur.execute("DELETE FROM projects WHERE id=?", (project_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("start"))

if __name__ == "__main__":
    app.run(debug=True)
