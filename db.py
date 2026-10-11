import psycopg2
from sqlalchemy import create_engine, text

# PostgreSQL connection string matching docker-compose.yml
DATABASE_URL = "postgresql://vigilguard_user:local_secure_password@localhost:5432/vigilguard_db"

def test_postgres_connection():
    try:
        engine = create_engine(DATABASE_URL)
        with engine.connect() as connection:
            result = connection.execute(text("SELECT version();"))
            db_version = result.scalar()
            print(f"🟢 PostgreSQL Connection Successful! Version: {db_version}")
    except Exception as e:
        print(f"❌ PostgreSQL Connection Failed: {e}")

if __name__ == "__main__":
    test_postgres_connection()