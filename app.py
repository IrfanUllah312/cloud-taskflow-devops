"""TaskFlow: a small, authenticated Flask application for a DevOps lab."""
import functools
import hmac
import logging
import os
import secrets
import sqlite3
from pathlib import Path

from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get('SECRET_KEY') or secrets.token_hex(32),
        DATABASE=os.environ.get('DATABASE_PATH', str(Path(app.instance_path) / 'taskflow.db')),
        ADMIN_PASSWORD=os.environ.get('ADMIN_PASSWORD', ''),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.environ.get('COOKIE_SECURE', '0') == '1',
        MAX_CONTENT_LENGTH=64 * 1024,
        RELEASE=os.environ.get('APP_VERSION', 'local'),
        DEPLOYED_BY=os.environ.get('DEPLOYED_BY', 'local'),
    )
    if test_config:
        app.config.update(test_config)
    if not app.config['ADMIN_PASSWORD']:
        raise RuntimeError('Set ADMIN_PASSWORD before starting TaskFlow.')
    if len(app.config['ADMIN_PASSWORD']) < 12:
        raise RuntimeError('ADMIN_PASSWORD must contain at least 12 characters.')
    if os.environ.get('COOKIE_SECURE') == '1' and not os.environ.get('SECRET_KEY') and not app.testing:
        raise RuntimeError('Production requires a stable SECRET_KEY.')
    password_hash = generate_password_hash(app.config['ADMIN_PASSWORD'])
    logging.basicConfig(level=logging.INFO)

    def db():
        if 'db' not in g:
            g.db = sqlite3.connect(app.config['DATABASE'], timeout=20)
            g.db.row_factory = sqlite3.Row
            g.db.execute('PRAGMA foreign_keys=ON')
        return g.db

    @app.teardown_appcontext
    def close_db(error=None):
        connection = g.pop('db', None)
        if connection is not None:
            connection.close()

    Path(app.config['DATABASE']).parent.mkdir(parents=True, exist_ok=True)
    with app.app_context():
        db().executescript('''
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
                description TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                title TEXT NOT NULL, owner TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('To do','In progress','Done')),
                priority TEXT NOT NULL CHECK(priority IN ('Low','Medium','High')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        ''')
        db().commit()

    def login_required(view):
        @functools.wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get('authenticated'):
                return redirect(url_for('login'))
            return view(*args, **kwargs)
        return wrapped

    @app.before_request
    def protect_forms():
        if 'csrf' not in session:
            session['csrf'] = secrets.token_urlsafe(32)
        if request.method == 'POST':
            if not hmac.compare_digest(session['csrf'], request.form.get('csrf', '')):
                abort(400, 'Invalid form token. Reload the page and retry.')

    @app.after_request
    def security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self'; frame-ancestors 'none'; form-action 'self'"
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            if check_password_hash(password_hash, request.form.get('password', '')):
                session.clear()
                session['authenticated'] = True
                session['csrf'] = secrets.token_urlsafe(32)
                return redirect(url_for('dashboard'))
            flash('Incorrect password.', 'error')
            return render_template('login.html'), 401
        return render_template('login.html')

    @app.post('/logout')
    def logout():
        session.clear()
        return redirect(url_for('login'))

    @app.get('/')
    @login_required
    def dashboard():
        counts = dict(db().execute('SELECT status, count(*) FROM tasks GROUP BY status').fetchall())
        recent = db().execute('SELECT t.*, p.name AS project FROM tasks t JOIN projects p ON p.id=t.project_id ORDER BY t.id DESC LIMIT 6').fetchall()
        return render_template('dashboard.html', counts=counts, total=sum(counts.values()),
                               completion=round(100 * counts.get('Done', 0) / sum(counts.values())) if sum(counts.values()) else 0,
                               projects=db().execute('SELECT count(*) FROM projects').fetchone()[0], recent=recent)

    @app.route('/projects', methods=['GET', 'POST'])
    @login_required
    def projects():
        if request.method == 'POST':
            name = request.form.get('name', '').strip()
            description = request.form.get('description', '').strip()
            if not name or len(name) > 80 or len(description) > 500:
                abort(400, 'Project name is required (maximum 80 characters); description maximum 500.')
            try:
                db().execute('INSERT INTO projects(name,description) VALUES (?,?)', (name, description))
                db().commit()
            except sqlite3.IntegrityError:
                abort(400, 'A project with that name already exists.')
            flash('Project created.', 'success')
            return redirect(url_for('projects'))
        rows = db().execute('SELECT p.*, count(t.id) AS tasks FROM projects p LEFT JOIN tasks t ON p.id=t.project_id GROUP BY p.id ORDER BY p.id').fetchall()
        return render_template('projects.html', projects=rows)

    @app.route('/tasks', methods=['GET', 'POST'])
    @login_required
    def tasks():
        if request.method == 'POST':
            title = request.form.get('title', '').strip()
            owner = request.form.get('owner', '').strip()
            priority = request.form.get('priority', 'Medium')
            project_id = request.form.get('project_id', '')
            if not title or len(title) > 160 or not owner or len(owner) > 80 or priority not in ('Low', 'Medium', 'High'):
                abort(400, 'Valid title, owner and priority are required.')
            if not db().execute('SELECT id FROM projects WHERE id=?', (project_id,)).fetchone():
                abort(400, 'Select an existing project.')
            db().execute('INSERT INTO tasks(project_id,title,owner,status,priority) VALUES (?,?,?,?,?)',
                         (project_id, title, owner, 'To do', priority))
            db().commit()
            flash('Task created.', 'success')
            return redirect(url_for('tasks'))
        status = request.args.get('status', '')
        priority = request.args.get('priority', '')
        if status and status not in ('To do', 'In progress', 'Done'):
            abort(400, 'Unknown status.')
        if priority and priority not in ('Low', 'Medium', 'High'):
            abort(400, 'Unknown priority.')
        rows = db().execute('SELECT t.*,p.name AS project FROM tasks t JOIN projects p ON t.project_id=p.id WHERE (?="" OR t.status=?) AND (?="" OR t.priority=?) ORDER BY t.id DESC', (status,status,priority,priority)).fetchall()
        return render_template('tasks.html', tasks=rows, projects=db().execute('SELECT * FROM projects').fetchall(), selected=status, selected_priority=priority)

    @app.post('/tasks/<int:task_id>/status')
    @login_required
    def task_status(task_id):
        status = request.form.get('status')
        if status not in ('To do', 'In progress', 'Done'):
            abort(400, 'Unknown status.')
        result = db().execute('UPDATE tasks SET status=? WHERE id=?', (status,task_id))
        if not result.rowcount:
            abort(404)
        db().commit()
        return redirect(url_for('tasks'))

    @app.post('/tasks/<int:task_id>/delete')
    @login_required
    def delete_task(task_id):
        result = db().execute('DELETE FROM tasks WHERE id=?', (task_id,))
        if not result.rowcount:
            abort(404)
        db().commit()
        return redirect(url_for('tasks'))

    @app.get('/health')
    def health():
        try:
            db().execute('SELECT count(*) FROM projects').fetchone()
        except sqlite3.Error:
            app.logger.exception('Database health check failed')
            return jsonify(status='unhealthy'), 503
        return jsonify(status='ok', version=app.config['RELEASE'], deployed_by=app.config['DEPLOYED_BY'])

    @app.context_processor
    def metadata():
        return dict(release=app.config['RELEASE'], deployed_by=app.config['DEPLOYED_BY'])

    return app


if __name__ == '__main__':
    create_app().run(host='127.0.0.1', port=8000)
