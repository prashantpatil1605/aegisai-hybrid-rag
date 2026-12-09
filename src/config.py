# import os
# from dotenv import load_dotenv

# load_dotenv(override=True)

# SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").strip()
# SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "").strip()
# GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "").strip()

# EMBED_FUNCTION_URL: str = f"{SUPABASE_URL}/functions/v1/embed" if SUPABASE_URL else ""
# GROQ_MODEL: str = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b").strip()
# MAX_CHAT_HISTORY: int = 15


# def validate_config() -> list[str]:
#     missing = []
#     if not SUPABASE_URL:
#         missing.append("SUPABASE_URL")
#     if not SUPABASE_KEY:
#         missing.append("SUPABASE_KEY")
#     if not GROQ_API_KEY:
#         missing.append("GROQ_API_KEY")
#     return missing



import os
from dotenv import load_dotenv

load_dotenv(override=True)

SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "").strip()
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "").strip()

_default_embed_url = f"{SUPABASE_URL}/functions/v1/embed" if SUPABASE_URL else ""
EMBED_FUNCTION_URL: str = os.getenv("EMBED_FUNCTION_URL", _default_embed_url).strip()

GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()

try:
    MAX_CHAT_HISTORY: int = int(os.getenv("MAX_CHAT_HISTORY", "15").strip())
except ValueError:
    MAX_CHAT_HISTORY = 15


def validate_config() -> list[str]:
    missing = []
    if not SUPABASE_URL:
        missing.append("SUPABASE_URL")
    if not SUPABASE_KEY:
        missing.append("SUPABASE_KEY")
    if not GROQ_API_KEY:
        missing.append("GROQ_API_KEY")
    return missing




