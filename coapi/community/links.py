"""Server-only player association. Game privileges are expiring desired state."""
import hashlib
import secrets
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS pending(member TEXT PRIMARY KEY, digest TEXT UNIQUE, game TEXT, expires INTEGER);
CREATE TABLE IF NOT EXISTS replay(nonce TEXT PRIMARY KEY, expires INTEGER);
CREATE TABLE IF NOT EXISTS links(member TEXT PRIMARY KEY, game TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS server_leases(
    server TEXT NOT NULL, member TEXT REFERENCES links(member) ON DELETE CASCADE,
    until INTEGER NOT NULL, PRIMARY KEY(server, member));
CREATE TABLE IF NOT EXISTS revisions(server TEXT PRIMARY KEY, revision INTEGER);
"""


def open_store(path):
    db = sqlite3.connect(path, timeout=5)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    return db


def begin(db, member, now=None):
    now = int(time.time()) if now is None else now
    code = secrets.token_hex(8).upper()
    with db:
        if db.execute("SELECT 1 FROM links WHERE member=?", (member,)).fetchone():
            raise ValueError("ALREADY_LINKED")
        db.execute("DELETE FROM pending WHERE expires<=?", (now,))
        db.execute("INSERT OR REPLACE INTO pending VALUES(?,?,NULL,?)",
                   (member, hashlib.sha256(code.encode()).hexdigest(), now + 300))
    return code


def challenge(db, member, now=None):
    now = int(time.time()) if now is None else now
    result = db.execute("SELECT digest FROM pending WHERE member=? AND expires>? AND game IS NOT NULL",
                        (member, now)).fetchone()
    return result[0] if result else None


def confirm(db, member, expected_digest, now=None):
    now = int(time.time()) if now is None else now
    with db:
        row = db.execute("DELETE FROM pending WHERE member=? AND digest=? AND expires>? AND game IS NOT NULL "
                         "RETURNING game", (member, expected_digest, now)).fetchone()
        if not row:
            raise ValueError("REQUEST_EXPIRED")
        db.execute("INSERT INTO links VALUES(?,?)", (member, row[0]))


def unlink(db, member):
    with db:
        db.execute("DELETE FROM pending WHERE member=?", (member,))
        db.execute("DELETE FROM links WHERE member=?", (member,))


def reconcile(db, server, approved_members, now=None):
    """Supply a fresh authoritative role snapshot, or None if Discord is offline."""
    now = int(time.time()) if now is None else now
    with db:
        if not isinstance(server, str) or not server.strip() or isinstance(approved_members, (str, bytes)):
            raise ValueError("SERVER_OR_ROSTER")
        db.execute("DELETE FROM server_leases WHERE until<=?", (now,))
        if approved_members is not None:
            db.execute("DELETE FROM server_leases WHERE server=?", (server,))
            db.executemany("INSERT INTO server_leases SELECT ?,member,? FROM links WHERE member=?",
                           [(server, now + 120, member) for member in set(approved_members)])
        rev = db.execute("INSERT INTO revisions VALUES(?,1) ON CONFLICT(server) DO UPDATE "
                         "SET revision=revision+1 RETURNING revision", (server,)).fetchone()[0]
        rows = db.execute("SELECT game,until FROM links JOIN server_leases USING(member) "
                          "WHERE server=? ORDER BY game", (server,)).fetchall()
        if len(rows) > 128:
            raise ValueError("POLICY_CAPACITY")
    return {"schemaVersion": 2, "server": server, "revision": rev, "validUntil": now + 120,
            "leases": [{"identity": game, "expires": until} for game, until in rows]}
