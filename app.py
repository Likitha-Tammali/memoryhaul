import sqlite3
import uuid
import io
from flask import (
    Flask, g, render_template, request, redirect, url_for,
    session, abort, send_file, flash
)
from werkzeug.security import generate_password_hash, check_password_hash
import qrcode
import os

app = Flask(__name__)
app.config['DATABASE'] = 'data.db'
app.config['SECRET_KEY'] = 'change-me-to-a-random-secret'


def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(app.config['DATABASE'])
        db.row_factory = sqlite3.Row
    return db


def init_db():
    db = get_db()
    db.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL
    )
    ''')
    db.execute('''
    CREATE TABLE IF NOT EXISTS contents (
        id TEXT PRIMARY KEY,
        owner_id INTEGER,
        title TEXT,
        body TEXT,
        password_hash TEXT,
        FOREIGN KEY(owner_id) REFERENCES users(id)
    )
    ''')
    db.commit()


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def query_db(query, args=(), one=False):
    cur = get_db().execute(query, args)
    rv = cur.fetchall()
    cur.close()
    return (rv[0] if rv else None) if one else rv


def login_required(f):
    from functools import wraps

    @wraps(f)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login', next=request.path))
        return f(*args, **kwargs)

    return wrapped


@app.route('/')
def index():
    user = None
    contents = []
    if 'user_id' in session:
        user = query_db('SELECT * FROM users WHERE id = ?', [session['user_id']], one=True)
        contents = query_db('SELECT * FROM contents WHERE owner_id = ?', [user['id']])
    return render_template('index.html', user=user, contents=contents)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        if not username or not password:
            flash('Username and password required')
            return redirect(url_for('register'))
        pw_hash = generate_password_hash(password)
        try:
            db = get_db()
            db.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', (username, pw_hash))
            db.commit()
            flash('Registered successfully, please log in')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username already taken')
            return redirect(url_for('register'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = query_db('SELECT * FROM users WHERE username = ?', [username], one=True)
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            next_url = request.args.get('next') or url_for('index')
            return redirect(next_url)
        flash('Invalid credentials')
        return redirect(url_for('login'))
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect(url_for('index'))


@app.route('/create', methods=['GET', 'POST'])
def create():
    # content creation does not require login; owner_id is optional
    if request.method == 'POST':
        title = request.form.get('title', '')
        body = request.form.get('body', '')
        view_password = request.form.get('view_password', '')
        cid = str(uuid.uuid4())
        pw_hash = generate_password_hash(view_password) if view_password else None
        owner = session.get('user_id')
        db = get_db()
        db.execute('INSERT INTO contents (id, owner_id, title, body, password_hash) VALUES (?, ?, ?, ?, ?)',
                   (cid, owner, title, body, pw_hash))
        db.commit()
        return redirect(url_for('content_created', cid=cid))
    return render_template('create.html')


@app.route('/created/<cid>')
@login_required
def content_created(cid):
    qr_url = url_for('qrcode_img', cid=cid, _external=True)
    view_url = url_for('view_content', cid=cid, _external=True)
    return render_template('view.html', qr_url=qr_url, view_url=view_url, cid=cid)


@app.route('/qrcode/<cid>')
def qrcode_img(cid):
    target = url_for('view_content', cid=cid, _external=True)
    img = qrcode.make(target)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return send_file(buf, mimetype='image/png')


def generate_qr_file(cid, owner_identifier='anon'):
    qr_dir = os.path.join(os.path.dirname(__file__), 'qrcodes')
    os.makedirs(qr_dir, exist_ok=True)
    filename = f"{cid}_{owner_identifier}.png"
    path = os.path.join(qr_dir, filename)
    url = url_for('view_content', cid=cid, _external=True)
    img = qrcode.make(url)
    img.save(path)
    return path


@app.route('/content/<cid>', methods=['GET', 'POST'])
def view_content(cid):
    # Per-content password protection: anyone with the password can view
    content = query_db('SELECT * FROM contents WHERE id = ?', [cid], one=True)
    if not content:
        abort(404)

    unlocked_key = f'unlocked_{cid}'
    if session.get(unlocked_key):
        return render_template('content.html', content=content)

    # If no password is set on content, show directly
    if not content['password_hash']:
        session[unlocked_key] = True
        return render_template('content.html', content=content)

    # Accept password from query parameter (useful for QR links that embed the password)
    pw_arg = request.args.get('pw')
    if pw_arg:
        if content['password_hash'] and check_password_hash(content['password_hash'], pw_arg):
            session[unlocked_key] = True
            return render_template('content.html', content=content)
        else:
            flash('Invalid password in link')
            return render_template('content_password.html', cid=cid)

    # Handle password submission
    if request.method == 'POST':
        pw = request.form.get('password', '')
        if check_password_hash(content['password_hash'], pw):
            session[unlocked_key] = True
            return render_template('content.html', content=content)
        flash('Incorrect password')
        return redirect(url_for('view_content', cid=cid))

    # Show password entry form
    return render_template('content_password.html', cid=cid)


@app.route('/dashboard')
@login_required
def dashboard():
    user = query_db('SELECT * FROM users WHERE id = ?', [session['user_id']], one=True)
    contents = query_db('SELECT * FROM contents WHERE owner_id = ?', [user['id']])
    return render_template('dashboard.html', contents=contents, user=user)


@app.route('/regenerate_qr/<cid>')
@login_required
def regenerate_qr(cid):
    content = query_db('SELECT * FROM contents WHERE id = ?', [cid], one=True)
    if not content or content['owner_id'] != session['user_id']:
        abort(403)
    owner_ident = session.get('user_id') or 'anon'
    generate_qr_file(cid, owner_identifier=owner_ident)
    flash('QR regenerated')
    return redirect(url_for('dashboard'))


@app.route('/delete_content/<cid>', methods=['POST'])
@login_required
def delete_content(cid):
    content = query_db('SELECT * FROM contents WHERE id = ?', [cid], one=True)
    if not content or content['owner_id'] != session['user_id']:
        abort(403)
    db = get_db()
    db.execute('DELETE FROM contents WHERE id = ?', [cid])
    db.commit()
    flash('Content deleted')
    return redirect(url_for('dashboard'))


# Initialize database on startup
with app.app_context():
    init_db()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=int(os.getenv('PORT', 5000)))
