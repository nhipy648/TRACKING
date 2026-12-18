
from backend.app.database import supabase


def test_database():
    result = (
        supabase
        .table("emails")
        .select("id")
        .limit(1)
        .execute()
    )

    print("SUPABASE CONNECTION SUCCESS!")
    print("Database response:", result.data)


if __name__ == "__main__":
    test_database()

