
import os
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client, Client

# Load environment variables
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(ENV_FILE, override=True)

# Supabase configuration
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

# Public tracking URL
BASE_URL = os.getenv(
    "BASE_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError("Missing Supabase credentials in .env")

# Initialize Supabase
supabase: Client = create_client(
    SUPABASE_URL,
    SUPABASE_KEY
)

print("Supabase client initialized successfully!")
