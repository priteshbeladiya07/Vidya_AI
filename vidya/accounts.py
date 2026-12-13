"""Local learner accounts and revocable browser sessions."""
import json
import re
import secrets
import sqlite3
import threading
import time

from flask import g, jsonify, redirect, render_template, request
from werkzeug.security import check_password_hash, generate_password_hash

from .materials import Problem
from .store import workspace_id

GUEST_COOKIE = "vidya_workspace"
LOGIN_COOKIE = "vidya_login"
LIFETIME = 7 * 86400
HASH_METHOD = "scrypt:65536:8:2"


def identify(store, defaults):
    g.user = None
    login = request.cookies.get(LOGIN_COOKIE, "")
    guest = request.cookies.get(GUEST_COOKIE, "")
    with store.connect() as db:
        row = None
        if login:
            row = db.execute(
                "SELECT w.id,w.prefs,a.name,a.email FROM login_session s "
                "JOIN account a ON a.workspace=s.workspace JOIN workspace w ON w.id=s.workspace "
                "WHERE s.token_hash=? AND s.expires>?", (workspace_id(login), int(time.time())),
            ).fetchone()
            if row:
                g.user = {"name": row["name"], "email": row["email"]}
        # A guest token ceases to grant access as soon as its workspace is registered.
        if not row and re.fullmatch(r"[A-Za-z0-9_-]{43}", guest):
            row = db.execute(
                "SELECT id,prefs FROM workspace WHERE id=? AND NOT EXISTS "
                "(SELECT 1 FROM account WHERE workspace=workspace.id)", (workspace_id(guest),),
            ).fetchone()
        if row:
            g.workspace = row["id"]
            g.prefs = {**defaults, **json.loads(row["prefs"])}
        else:
            g.new_cookie = secrets.token_urlsafe(32)
            g.workspace = workspace_id(g.new_cookie)
            g.prefs = defaults.copy()
            db.execute("INSERT INTO workspace(id) VALUES(?)", (g.workspace,))
    g.scope = workspace_id(("account:" if g.user else "guest:") + g.workspace)


def install_accounts(app, store):
    attempts: dict[str, list[float]] = {}
    lock = threading.Lock()

    def throttle(email):
        now = time.monotonic()
        address = "address:" + (request.remote_addr or "local")
        with lock:
            for key in list(attempts):
                if attempts[key][-1] <= now - 60:
                    del attempts[key]
            for key, limit in ((address, 30), (email, 8)):
                recent = [t for t in attempts.get(key, []) if t > now - 60]
                if len(recent) >= limit:
                    raise Problem("Too many attempts. Wait a minute and try again.", 429)
                attempts[key] = [*recent, now]

    @app.get("/login")
    @app.get("/register")
    @app.get("/guest")
    def account_page():
        if g.user:
            return redirect("/#settings")
        return render_template("account.html", mode=request.path[1:], scope=g.scope)

    @app.post("/api/auth/register")
    @app.post("/api/auth/login")
    def authenticate():
        if g.user:
            raise Problem("Sign out before switching accounts.", 409)
        data = request.get_json()
        if not isinstance(data, dict):
            raise Problem("Enter your email and password.")
        email, password = data.get("email"), data.get("password")
        if not isinstance(email, str) or len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()):
            raise Problem("Enter a valid email address.")
        email = email.strip().casefold()
        if not isinstance(password, str) or not password.strip() or len(password) > 256:
            raise Problem("Enter a password of up to 256 characters.")
        throttle(email)
        register = request.path.endswith("/register")
        token = secrets.token_urlsafe(32)
        with store.connect() as db:
            if register:
                name = data.get("name")
                if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
                    raise Problem("Enter your name in 60 characters or fewer.")
                if len(password) < 12:
                    raise Problem("Use at least 12 characters for your password.")
                if password != data.get("confirmation"):
                    raise Problem("Your passwords do not match.")
                hashed = generate_password_hash(password, method=HASH_METHOD)
                workspace = g.workspace
                try:
                    db.execute("INSERT INTO account(workspace,email,name,password_hash) VALUES(?,?,?,?)",
                               (workspace, email, name.strip(), hashed))
                except sqlite3.IntegrityError:
                    raise Problem("Could not register this workspace. Try signing in or use another email.", 409) from None
            else:
                row = db.execute("SELECT workspace,password_hash FROM account WHERE email=?", (email,)).fetchone()
                if not row:
                    generate_password_hash(password, method=HASH_METHOD)
                if not row or not check_password_hash(row["password_hash"], password):
                    raise Problem("The email or password is incorrect.", 401)
                workspace = row["workspace"]
            now = int(time.time())
            db.execute("DELETE FROM login_session WHERE expires<=?", (now,))
            db.execute("INSERT INTO login_session(token_hash,workspace,expires) VALUES(?,?,?)",
                       (workspace_id(token), workspace, now + LIFETIME))
        response = jsonify(signedIn=True)
        response.set_cookie(LOGIN_COOKIE, token, max_age=LIFETIME, httponly=True,
                            secure=app.config["VIDYA_SECURE_COOKIE"], samesite="Lax")
        if register:
            g.new_cookie = None
            response.delete_cookie(GUEST_COOKIE)
        return response

    @app.post("/api/auth/logout")
    def logout():
        if not request.is_json:
            raise Problem("Sign out from your workspace.")
        with store.connect() as db:
            db.execute("DELETE FROM login_session WHERE token_hash=?",
                       (workspace_id(request.cookies.get(LOGIN_COOKIE, "")),))
        response = jsonify(signedIn=False)
        response.delete_cookie(LOGIN_COOKIE)
        return response
