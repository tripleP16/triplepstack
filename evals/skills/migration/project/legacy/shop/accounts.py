import hashlib

from shop import db

MAX_FAILED = 5


def login(username, password):
    user = db.query("SELECT * FROM users WHERE username = '" + username + "'")
    if user is None:
        return None
    if user["locked"]:
        return None
    if user["password"] == hashlib.md5(password.encode()).hexdigest():
        db.execute("UPDATE users SET failed = 0 WHERE id = %s" % user["id"])
        return user
    failed = user["failed"] + 1
    db.execute("UPDATE users SET failed = %s, locked = %s WHERE id = %s" % (failed, failed >= MAX_FAILED, user["id"]))
    return None
