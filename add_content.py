import sqlite3
import uuid
import secrets
import argparse
import os
import qrcode
from urllib.parse import quote_plus
from werkzeug.security import generate_password_hash

DB = 'data.db'


def get_db():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    return db


def ensure_tables():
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
    db.close()


def find_or_create_user(db, username):
    cur = db.execute('SELECT * FROM users WHERE username = ?', (username,))
    row = cur.fetchone()
    if row:
        return row['id'], None
    # create user with random password
    pw = secrets.token_urlsafe(8)
    ph = generate_password_hash(pw)
    cur = db.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', (username, ph))
    db.commit()
    return cur.lastrowid, pw


def add_content(title, body, view_password, owner, embed=False):
    ensure_tables()
    db = get_db()
    owner_id = None
    owner_password = None
    if owner:
        owner_id, owner_password = find_or_create_user(db, owner)

    cid = str(uuid.uuid4())
    pw_hash = generate_password_hash(view_password) if view_password else None
    db.execute('INSERT INTO contents (id, owner_id, title, body, password_hash) VALUES (?, ?, ?, ?, ?)',
               (cid, owner_id, title, body, pw_hash))
    db.commit()
    db.close()
    # generate QR code for this content; by default QR encodes the content view URL
    qr_dir = os.path.join(os.path.dirname(__file__), 'qrcodes')
    os.makedirs(qr_dir, exist_ok=True)
    filename = f"{cid}_{owner or 'anon'}.png"
    qr_path = os.path.join(qr_dir, filename)
    # default URL (without password embedded). Honor APP_BASE_URL environment variable so
    # QR links can point to a publicly reachable address (useful when sending QR to other devices).
    base = os.environ.get('APP_BASE_URL', 'http://127.0.0.1:5000').rstrip('/')
    url = f"{base}/content/{cid}"
    if embed and view_password:
        url = f"{url}?pw={quote_plus(view_password)}"
    img = qrcode.make(url)
    img.save(qr_path)
    return cid, owner_password, qr_path, url


def main():
    p = argparse.ArgumentParser(description='Add password-protected content to data.db')
    p.add_argument('--title', required=False, default='', help='Content title')
    p.add_argument('--body', required=True, help='Content body text')
    p.add_argument('--password', required=True, help='View password to protect this content')
    p.add_argument('--owner', required=False, help='Optional owner username')
    p.add_argument('--embed-password', action='store_true', help='Embed the view password into the generated QR URL')
    args = p.parse_args()

    cid, owner_pw, qr_path, url = add_content(args.title, args.body, args.password, args.owner, embed=args.embed_password)
    print('Content created:')
    print('  id:', cid)
    print('  view URL:', url)
    print('  view password: (the password you provided)')
    print('  qr file:', qr_path)
    if args.owner:
        if owner_pw:
            print('  owner created:', args.owner)
            print('  owner password (random):', owner_pw)
        else:
            print('  owner exists:', args.owner)


if __name__ == '__main__':
    main()
