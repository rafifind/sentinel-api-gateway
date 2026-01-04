# main.py
import os
from datetime import datetime
from typing import List, Dict

try:
    from fastapi import FastAPI, Depends, HTTPException
    from fastapi.security import APIKeyHeader
except ImportError as e:
    raise SystemExit(
        "FastAPI not installed. Install dependencies first:\n"
        "  pip install \"fastapi[standard]\" uvicorn pandas pydantic\n"
        "Then run:\n"
        "  uvicorn main:app --reload\n"
        "Or simply:\n"
        "  python main.py"
    ) from e
import pandas as pd
from pydantic import BaseModel

# Optional .env support if python-dotenv available
try:
    from dotenv import load_dotenv  # type: ignore
    load_dotenv()
except Exception:
    pass

# --- CONFIGURATION & SETUP ---
app = FastAPI(title="Sentinel: Digital Fingerprint API", version="2.1")
DATA_FILE = os.getenv("DATA_FILE", "data_sumbar.csv")

def load_dataframe(path: str) -> pd.DataFrame:
    if not os.path.exists(path):
        raise SystemExit(
            f"Data file '{path}' not found. Set DATA_FILE env var or place the file in the working directory."
        )
    try:
        df_local = pd.read_csv(path, dtype={"nik": str})
    except Exception as err:
        raise SystemExit(f"Failed to read CSV '{path}': {err}") from err
    if "nik" not in df_local.columns:
        raise SystemExit("Column 'nik' is required in the data file.")
    df_local["nik"] = df_local["nik"].astype(str).str.strip()
    return df_local

df = load_dataframe(DATA_FILE)


# --- PART 1: FINGERPRINTING LOGIC ---
def generate_trace_fingerprint(user_identity: str) -> str:
    """
    Generates a deterministic unique 'fingerprint' based on the user identity and timestamp.
    This acts as a watermark for data lineage tracking.
    """
    timestamp = int(datetime.now().timestamp())
    # Example: FINGERPRINT-FOR-AGENCY_A-1724203200
    return f"FINGERPRINT-FOR-{user_identity.replace(' ', '_').upper()}-{timestamp}"


# --- PART 2: API KEY VALIDATION ---
API_KEY_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=True)

def _parse_api_keys(spec: str) -> Dict[str, str]:
    """Parse env style value: API_KEYS="KEY1:Agency A,KEY2:Agency B" """
    result: Dict[str, str] = {}
    for part in spec.split(','):
        part = part.strip()
        if not part or ':' not in part:
            continue
        k, v = part.split(':', 1)
        result[k.strip()] = v.strip()
    return result

# [WARNING] THESE KEYS ARE FOR DEMONSTRATION/DEVELOPMENT PURPOSES ONLY.
# IN PRODUCTION, USE A SECURE VAULT OR DATABASE.
_default_keys = {
    "KUNCI-RAHASIA-UNTUK-DKI": "Dinas DKI Jakarta",
    "KUNCI-RAHASIA-UNTUK-JABAR": "Dinas Jawa Barat",
    "KUNCI-RAHASIA-INTERNAL": "Internal Team",
}

if os.getenv("API_KEYS"):
    VALID_API_KEYS = _parse_api_keys(os.getenv("API_KEYS", "")) or _default_keys
else:
    VALID_API_KEYS = _default_keys

def get_user_identity(api_key: str = Depends(api_key_header)):
    """
    Validates the incoming API Key and resolves it to a user identity.
    """
    if api_key in VALID_API_KEYS:
        return VALID_API_KEYS[api_key]
    else:
        raise HTTPException(status_code=403, detail="Invalid API Key.")


# --- PART 3: DATA MODELS & ENDPOINTS ---
class Record(BaseModel):
    # This model defines the schema exposed to the user.
    # Note: 'key' is intentionally omitted here to keep the fingerprint backend-internal if needed,
    # or it can be added if the user needs to see their trace ID.
    nik: str
    full_name: str
    address: str
    state: str

@app.get("/data", response_model=List[Record], tags=["Data"])
def get_fingerprinted_data(
    # 'Depends' automatically executes get_user_identity.
    # If API Key is valid, 'user_identity' contains the agency name.
    # If invalid, execution stops with 403 error.
    user_identity: str = Depends(get_user_identity)
):
    """
    Returns the dataset with a unique 'digital fingerprint' injected
    based on the authenticated API Key.
    """
    # Clone dataframe to preserve original state
    df_fingerprinted = df.copy()

    # Generate the trace key
    fingerprint_key = generate_trace_fingerprint(user_identity)
    
    # Inject the key into the dataset context
    df_fingerprinted['key'] = fingerprint_key

    # In a real production system, we would log this 'fingerprint_key' alongside the
    # requester IP and timestamp to an immutable audit log here.
    print("--- SERVER-SIDE AUDIT LOG ---")
    print(f"Serving data to: {user_identity} | Trace ID: {fingerprint_key}")

    return df_fingerprinted.to_dict(orient="records")


@app.get("/health", tags=["Health"])
def health():
    return {
        "status": "ok",
        "records": len(df),
        "data_file": DATA_FILE,
        "version": app.version,
    }

if __name__ == "__main__":
    import uvicorn
    reload_flag = os.getenv("RELOAD", "0") == "1"
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port, reload=reload_flag)