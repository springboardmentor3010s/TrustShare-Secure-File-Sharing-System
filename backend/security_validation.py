import argparse
import secrets
import urllib.error
import urllib.parse
import urllib.request


def request(method, url, body=None, headers=None):
    data = None
    request_headers = dict(headers or {})
    if body is not None:
        if isinstance(body, dict):
            data = urllib.parse.urlencode(body).encode()
            request_headers.setdefault(
                "Content-Type",
                "application/x-www-form-urlencoded",
            )
        else:
            data = body
    req = urllib.request.Request(
        url,
        data=data,
        headers=request_headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as response:
        return response.code, response.headers, response.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000")
    args = parser.parse_args()
    base = args.api.rstrip("/")
    email = f"security-{secrets.token_hex(6)}@example.com"
    password = secrets.token_urlsafe(18)

    checks = []

    status, headers, _ = request("GET", f"{base}/health")
    checks.append(("Health endpoint", status == 200))
    checks.append(("Security headers", all(
        name.lower() in headers
        for name in ("x-content-type-options", "x-frame-options", "referrer-policy", "permissions-policy")
    )))

    status, _, _ = request(
        "GET",
        f"{base}/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )
    checks.append(("Bearer token rejection", status == 401))

    status, _, _ = request(
        "POST",
        f"{base}/auth/register",
        body=(
            f'{{"email":{email!r},"password":"{password}"}}'
            .replace("'", '"')
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    checks.append(("Individual registration", status == 201))

    status, _, _ = request(
        "POST",
        f"{base}/auth/user/login",
        body={"username": email, "password": "wrong-password"},
    )
    checks.append(("Failed login rejection", status == 401))

    status, _, _ = request(
        "GET",
        f"{base}/files/shared",
        headers={"X-Share-Token": "invalid-share-token"},
    )
    checks.append(("Invalid external share rejection", status in (404, 410)))

    print("TrustShare security workflow validation")
    failed = 0
    for name, passed in checks:
        print(f"[{'PASS' if passed else 'FAIL'}] {name}")
        if not passed:
            failed += 1
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
