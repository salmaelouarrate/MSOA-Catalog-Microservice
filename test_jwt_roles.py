from jwt_guard import require_role
from fastapi import HTTPException

check = require_role("ADMIN")

for role in ["CUSTOMER", "ADMIN"]:
    try:
        result = check(claims={"role": role})
        print(role, "ACCEPTED")
    except HTTPException as e:
        print(role, e.status_code, e.detail)
