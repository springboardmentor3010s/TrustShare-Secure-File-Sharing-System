
from pathlib import Path

main = Path("main.py")

if not main.exists():
    raise SystemExit(
        "Run this script from the backend folder containing main.py."
    )

source = main.read_text(encoding="utf-8")

import_line = "from routers import organization_sharing"
include_line = "app.include_router(organization_sharing.router)"

if import_line not in source:
    marker = "from routers import sharing"

    if marker not in source:
        raise SystemExit(
            "Could not find the existing sharing router import. "
            "Add the organization_sharing import beside your other router imports."
        )

    source = source.replace(
        marker,
        marker + "\n" + import_line,
        1
    )

if include_line not in source:
    marker = "app.include_router(sharing.router)"

    if marker not in source:
        raise SystemExit(
            "Could not find the existing sharing router registration. "
            "Add app.include_router(organization_sharing.router) "
            "beside your other include_router calls."
        )

    source = source.replace(
        marker,
        marker + "\n" + include_line,
        1
    )

main.write_text(source, encoding="utf-8")

print("Organization sharing router registered successfully.")
