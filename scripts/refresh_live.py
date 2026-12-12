"""One scheduled portal check. The running app owns credentials, locking and activation."""

import sys

import httpx


def main() -> int:
    origin = "http://127.0.0.1:8000"
    try:
        with httpx.Client(base_url=origin, timeout=240, trust_env=False) as client:
            health = client.get("/api/health", timeout=5).raise_for_status().json()
            if health.get("mode") != "live":
                print("Skipped: server is not in live mode.")
                return 0
            response = client.post("/api/data/refresh", headers={"Origin": origin}, json={"source": "portal"})
            if response.status_code == 409 and response.json().get("code") == "refresh_in_progress":
                print("Skipped: a refresh is already running.")
                return 0
            result = response.raise_for_status().json()
    except (httpx.HTTPError, ValueError) as exc:
        print(f"Live refresh unavailable: {type(exc).__name__}")
        return 1
    refresh = result["lastRefresh"]
    print(f'{refresh["attemptedAt"]} portal: {refresh["result"]}; {len(result["changedCaseIds"])} changed cases')
    if refresh["result"] == "failed":
        print(refresh["errorCode"])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
