# Thin wrapper over the MySQL connection the old servers set up at boot.
_connection = None


def execute(sql):
    cursor = _connection.cursor()
    cursor.execute(sql)
    return cursor.lastrowid


def query(sql):
    cursor = _connection.cursor(dictionary=True)
    cursor.execute(sql)
    return cursor.fetchone()
