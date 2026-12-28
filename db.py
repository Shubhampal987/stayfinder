import os
import mysql.connector
from dotenv import load_dotenv

load_dotenv()

def get_connection():
    config = {
        "host": os.environ.get("DB_HOST", "localhost"),
        "port": int(os.environ.get("DB_PORT", 3306)),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("DB_PASSWORD", ""),
        "database": os.environ.get("DB_NAME", "stayfinder"),
    }
    ca = os.environ.get("DB_SSL_CA")
    if ca:  # TiDB ke liye SSL
        config.update(ssl_ca=ca, ssl_verify_cert=True, ssl_verify_identity=True)
    return mysql.connector.connect(**config)