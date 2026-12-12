"""Read the OpenAI key from env or the main checkout's Karim/.env without printing it."""
import os, re, pathlib

ENV_FILES = [pathlib.Path(__file__).resolve().parents[2] / "Karim/.env", pathlib.Path("/Users/kiko/Desktop/2KO/Karim/.env")]

def api_key():
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    for env in ENV_FILES:
        if env.exists():
            for line in env.read_text().splitlines():
                m = re.match(r"\s*OPEN_?AI_API_KEY\s*=\s*['\"]?([^'\"\s]+)", line)
                if m:
                    return m.group(1)
    raise SystemExit("no OpenAI key (OPENAI_API_KEY or Karim/.env OPEN_AI_API_KEY)")

def client():
    from openai import OpenAI
    return OpenAI(api_key=api_key())
