"""Project package.

PyMySQL is a pure-Python drop-in for mysqlclient; installing it under the
``MySQLdb`` name lets Django's MySQL backend use it without a compiler.
"""

try:  # pragma: no cover - trivial shim
    import pymysql

    pymysql.install_as_MySQLdb()
except ImportError:  # pragma: no cover - MySQL is optional in tests
    pass
