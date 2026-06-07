# Phase 2 — User & Auth System (Detailed Execution Plan)

## Step 0: Verify Dependencies

Add these to `pyproject.toml`:
```
poetry add bcrypt pyjwt
```

No new dev dependencies needed (existing: pytest, httpx, pytest-asyncio).

---

## Step 1: Directory Structure

```
app/services/
  __init__.py             (empty)
  password_service.py     — bcrypt hash/verify
  token_service.py        — JWT create/decode

tests/unit/
  test_password_service.py   (8 tests)
  test_token_service.py      (10 tests)

tests/integration/
  test_auth_api.py           (14 tests)
  test_users_api.py          (18 tests)
```

---

## Step 2: Config Additions (`app/core/config.py`)

```python
# Already exists:
# SECRET_KEY, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS

# Add nothing new — existing SECRET_KEY and token expiry settings are sufficient.
# Rename SECRET_KEY -> JWT_SECRET_KEY for clarity if desired (not required).
```

No config changes needed — the existing `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, and `REFRESH_TOKEN_EXPIRE_DAYS` are already sufficient for JWT.

---

## Step 3: Token Schema Design

### Access Token Payload
```json
{
  "sub": "uuid (user_id)",
  "role": "admin | standard_user",
  "type": "access",
  "iat": 1717000000,
  "exp": 1717001800
}
```

### Refresh Token Payload
```json
{
  "sub": "uuid (user_id)",
  "type": "refresh",
  "iat": 1717000000,
  "exp": 1717604800
}
```

### Token Response Body
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer"
}
```

---

## Step 4: Data Dependencies

### Request/Response Schemas (`app/schemas/`)

Create `app/schemas/__init__.py` and `app/schemas/auth.py`.

```python
# app/schemas/auth.py

class RegisterRequest(BaseModel):
    email: EmailStr         # max_length=255
    username: str           # min_length=3, max_length=100, pattern=^[a-zA-Z0-9_]+$
    password: str           # min_length=8
    full_name: str          # min_length=1, max_length=255

class LoginRequest(BaseModel):
    username: str
    password: str

class RefreshRequest(BaseModel):
    refresh_token: str

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class UserResponse(BaseModel):
    id: UUID
    email: str
    username: str
    full_name: str
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime

class UpdateUserRequest(BaseModel):
    email: Optional[EmailStr] = None     # max_length=255
    full_name: Optional[str] = None      # max_length=255
    username: Optional[str] = None       # min_length=3, max_length=100

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str                    # min_length=8
```

---

## Step 5: Service Layer (`app/services/`)

### 5.1 Password Service (`password_service.py`)

```python
def hash_password(password: str) -> str:
    """Hash a password with bcrypt. Returns $2b$ hash string."""

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its bcrypt hash."""
```

Algorithm: bcrypt with default rounds (12). Uses `bcrypt.hashpw` and `bcrypt.checkpw`.

### 5.2 Token Service (`token_service.py`)

```python
def create_access_token(user_id: UUID, role: str) -> str:
    """Create a JWT access token. Expiry from settings.ACCESS_TOKEN_EXPIRE_MINUTES."""

def create_refresh_token(user_id: UUID) -> str:
    """Create a JWT refresh token. Expiry from settings.REFRESH_TOKEN_EXPIRE_DAYS."""

def decode_token(token: str) -> dict:
    """Decode and validate a JWT token. Raises ValueError on invalid/expired."""
```

Algorithm: HS256. Secret key from `settings.SECRET_KEY`.

### 5.3 Auth Service (`auth_service.py`)

```python
def register(db: Session, request: RegisterRequest) -> User:
    """Create a new user. Check email/username uniqueness. Raise ConflictException."""

def login(db: Session, request: LoginRequest) -> tuple[str, str]:
    """Authenticate user. Return (access_token, refresh_token).
    Raise UnauthorizedException on bad credentials.
    Raise ForbiddenException if user is not active."""

def refresh_token(db: Session, refresh_token_str: str) -> tuple[str, str]:
    """Validate refresh token. Return new (access_token, refresh_token).
    Raise UnauthorizedException on invalid/expired."""
```

### 5.4 User Service (`user_service.py`)

```python
def get_user_by_id(db: Session, user_id: UUID) -> User | None:
def get_user_by_username(db: Session, username: str) -> User | None:
def get_user_by_email(db: Session, email: str) -> User | None:
def get_users(db: Session, skip: int = 0, limit: int = 100) -> list[User]:
def update_user(db: Session, user_id: UUID, request: UpdateUserRequest) -> User:
def change_password(db: Session, user_id: UUID, current: str, new: str) -> None:
def deactivate_user(db: Session, user_id: UUID, current_user_id: UUID) -> User:
def reactivate_user(db: Session, user_id: UUID) -> User:
```

---

## Step 6: Dependencies (`app/api/deps.py`)

Update to add:

```python
async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Extract and validate JWT from Authorization header.
    Decode token, look up user by sub (user_id).
    Raise UnauthorizedException if token invalid/expired.
    Raise ForbiddenException if user is not active."""

def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Require admin role. Raise ForbiddenException otherwise."""

# OAuth2PasswordBearer with tokenUrl="/v1/auth/login"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/login")
```

---

## Step 7: API Endpoints

### 7.1 Auth Router (`app/api/v1/auth.py`)

Each endpoint:

| Method | Path | Handler | Request Schema | Response Schema | Status |
|--------|------|---------|---------------|-----------------|--------|
| POST | /auth/register | `register_user` | RegisterRequest | UserResponse | 201 |
| POST | /auth/login | `login_user` | LoginRequest | TokenResponse | 200 |
| POST | /auth/refresh | `refresh_user_token` | RefreshRequest | TokenResponse | 200 |

#### POST /v1/auth/register
- Validate request body (422 on bad data)
- Check email uniqueness (409 on duplicate)
- Check username uniqueness (409 on duplicate)
- Hash password
- Create user
- Return 201 with user profile

#### POST /v1/auth/login
- Validate request body (422)
- Look up user by username (401 if not found)
- Verify password (401 if wrong)
- Check is_active (403 if inactive)
- Create access + refresh tokens
- Return 200 with token pair

#### POST /v1/auth/refresh
- Validate request body (422)
- Decode refresh token (401 if invalid/expired)
- Verify token type == "refresh" (401)
- Look up user (401 if not found)
- Create new token pair
- Return 200

### 7.2 Users Router (`app/api/v1/users.py`)

| Method | Path | Handler | Auth | Status |
|--------|------|---------|------|--------|
| GET | /users/me | `get_current_user_profile` | get_current_user | 200 |
| PATCH | /users/me | `update_own_profile` | get_current_user | 200 |
| PATCH | /users/me/password | `change_own_password` | get_current_user | 200 |
| GET | /users | `list_users` | require_admin | 200 |
| PATCH | /users/{user_id}/deactivate | `deactivate_user` | require_admin | 200 |
| PATCH | /users/{user_id}/reactivate | `reactivate_user` | require_admin | 200 |

#### GET /v1/users/me
- Return current user from token
- No DB lookup needed beyond token validation

#### PATCH /v1/users/me
- Validate update fields (422)
- Check email/username uniqueness if changed (409)
- Update user in DB
- Return updated profile

#### PATCH /v1/users/me/password
- Validate current + new password (422)
- Verify current password (400 if wrong)
- Validate new password length (422 if < 8)
- Hash and store new password
- Return 200

#### GET /v1/users
- Parse skip/limit query params
- Return paginated user list
- Exclude hashed_password from response

#### PATCH /v1/users/{user_id}/deactivate
- Verify user_id != current user (400)
- Set is_active = False
- Return updated user

#### PATCH /v1/users/{user_id}/reactivate
- Verify user is currently inactive (400 if already active)
- Set is_active = True
- Return updated user

---

## Step 8: Test Cases — Exhaustive

### 8.1 Unit: `test_password_service.py` (8 tests)

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_hash_password_returns_string` | password="SecurePass123!" | hash = hash_password(password) | isinstance(hash, str) |
| 2 | `test_hash_password_differs_from_input` | password="SecurePass123!" | hash = hash_password(password) | hash != password |
| 3 | `test_hash_password_includes_salt` | password="SecurePass123!" | hash = hash_password(password) | hash.startswith("$2b$") |
| 4 | `test_verify_password_correct` | password="SecurePass123!" | hash = hash_password(password); result = verify_password(password, hash) | result is True |
| 5 | `test_verify_password_incorrect` | password="SecurePass123!" | hash = hash_password(password); result = verify_password("WrongPass456!", hash) | result is False |
| 6 | `test_verify_password_empty` | hashed = hash_password("real") | result = verify_password("", hashed) | result is False |
| 7 | `test_hash_is_not_deterministic` | password="SamePass123" | h1 = hash_password(password); h2 = hash_password(password) | h1 != h2 (different salts) |
| 8 | `test_verify_password_special_chars` | password="P@$$w0rd!~#ábć" | hash = hash_password(password); result = verify_password(password, hash) | result is True |

### 8.2 Unit: `test_token_service.py` (10 tests)

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_create_access_token_returns_string` | user_id=uuid4(), role="admin" | token = create_access_token(user_id, role) | isinstance(token, str) and token.count(".") == 2 |
| 2 | `test_access_token_contains_sub` | user_id=uuid4() | token = create_access_token(user_id, "admin"); decoded = decode_token(token) | decoded["sub"] == str(user_id) |
| 3 | `test_access_token_contains_role` | role="admin" | token = create_access_token(uuid4(), role); decoded = decode_token(token) | decoded["role"] == "admin" |
| 4 | `test_access_token_has_type_access` | — | token = create_access_token(uuid4(), "user"); decoded = decode_token(token) | decoded["type"] == "access" |
| 5 | `test_access_token_has_expiry` | — | token = create_access_token(uuid4(), "user") | "exp" in decode_token(token) |
| 6 | `test_decode_token_valid` | token = create_access_token(uuid4(), "user") | decoded = decode_token(token) | all keys present: sub, role, type, exp, iat |
| 7 | `test_decode_token_expired` | token = create_access_token with 0 expiry via monkeypatch | decode_token(token) | raises ValueError |
| 8 | `test_decode_token_malformed` | token = "not.a.token" | decode_token(token) | raises ValueError |
| 9 | `test_refresh_token_has_type_refresh` | user_id=uuid4() | token = create_refresh_token(user_id); decoded = decode_token(token) | decoded["type"] == "refresh" |
| 10 | `test_refresh_token_longer_expiry` | user_id=uuid4() | at = decode_token(create_access_token(user_id, "user")); rt = decode_token(create_refresh_token(user_id)) | rt["exp"] > at["exp"] |

### 8.3 Integration: `test_auth_api.py` (14 tests)

All tests use `async_client` fixture from conftest.py.

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_register_success` | body=valid RegisterRequest | POST /v1/auth/register | 201, response has id/email/username/role/created_at, no hashed_password |
| 2 | `test_register_duplicate_email` | Register user1, then register with same email | POST /v1/auth/register (2nd) | 409, code="conflict" |
| 3 | `test_register_duplicate_username` | Register user1, then register with same username | POST /v1/auth/register (2nd) | 409, code="conflict" |
| 4 | `test_register_invalid_email` | body={email="not-an-email", ...} | POST /v1/auth/register | 422 |
| 5 | `test_register_short_password` | body={password="1234567", ...} | POST /v1/auth/register | 422 |
| 6 | `test_register_empty_body` | body={} | POST /v1/auth/register | 422 |
| 7 | `test_login_success` | Register user, then login | POST /v1/auth/login with correct creds | 200, response has access_token, refresh_token, token_type="bearer" |
| 8 | `test_login_wrong_password` | Register user | POST /v1/auth/login with wrong password | 401, code="unauthorized" |
| 9 | `test_login_nonexistent_user` | No prior registration | POST /v1/auth/login with unknown username | 401, code="unauthorized" |
| 10 | `test_login_inactive_user` | Register user, deactivate it (via DB) | POST /v1/auth/login | 403, code="forbidden" |
| 11 | `test_refresh_success` | Register, login to get refresh token | POST /v1/auth/refresh with valid refresh token | 200, new access_token + refresh_token |
| 12 | `test_refresh_expired_token` | Create expired token via service (0-expiry override) | POST /v1/auth/refresh | 401 |
| 13 | `test_refresh_invalid_token` | token="not-a-valid-jwt" | POST /v1/auth/refresh | 401 |
| 14 | `test_refresh_with_access_token` | Register, login to get access token | POST /v1/auth/refresh with access token | 401 |

### 8.4 Integration: `test_users_api.py` (18 tests)

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_get_me_authenticated` | Register + login user | GET /v1/users/me with valid access token | 200, email/username/role match registered user |
| 2 | `test_get_me_no_token` | No auth header | GET /v1/users/me | 401 |
| 3 | `test_get_me_expired_token` | Create expired token | GET /v1/users/me with expired token | 401 |
| 4 | `test_update_me_success` | Register + login, body={full_name="New Name"} | PATCH /v1/users/me with auth | 200, full_name updated |
| 5 | `test_update_me_duplicate_email` | Register user A + user B, try to update B's email to A's | PATCH /v1/users/me (as B) with A's email | 409 |
| 6 | `test_update_me_no_auth` | No token | PATCH /v1/users/me | 401 |
| 7 | `test_change_password_success` | Register + login, body={current_password, new_password} | PATCH /v1/users/me/password | 200, message="Password updated" |
| 8 | `test_change_password_wrong_current` | Register, wrong current_password | PATCH /v1/users/me/password | 400, code="bad_request" |
| 9 | `test_change_password_short_new` | new_password="1234567" (< 8) | PATCH /v1/users/me/password | 422 |
| 10 | `test_get_users_admin` | Create admin user + second user | GET /v1/users as admin | 200, list contains 2+ users |
| 11 | `test_get_users_standard_user` | Create standard user | GET /v1/users as standard user | 403, code="forbidden" |
| 12 | `test_get_users_no_auth` | No token | GET /v1/users | 401 |
| 13 | `test_deactivate_user_admin` | Create user to deactivate | PATCH /v1/users/{id}/deactivate as admin | 200, user.is_active=False |
| 14 | `test_deactivate_self` | Admin tries to deactivate self | PATCH /v1/users/{self_id}/deactivate as admin | 400, code="bad_request" |
| 15 | `test_deactivate_user_not_found` | Random UUID | PATCH /v1/users/{bad_id}/deactivate as admin | 404 |
| 16 | `test_deactivate_non_admin` | Standard user tries to deactivate | PATCH /v1/users/{id}/deactivate as standard user | 403 |
| 17 | `test_reactivate_user_admin` | Deactivate user, then reactivate | PATCH /v1/users/{id}/reactivate as admin | 200, user.is_active=True |
| 18 | `test_reactivate_already_active` | Active user | PATCH /v1/users/{id}/reactivate as admin | 400, code="bad_request" |

---

## Step 9: Implementation Order

Execute in this exact sequence — each step depends on prior steps:

```
 1. poetry add bcrypt pyjwt                   — dependencies
 2. app/services/__init__.py                   — empty file
 3. app/services/password_service.py           — hash + verify
 4. app/services/token_service.py              — create + decode tokens
 5. tests/unit/test_password_service.py        — 8 unit tests
 6. tests/unit/test_token_service.py           — 10 unit tests
 7. app/schemas/__init__.py                    — empty
 8. app/schemas/auth.py                        — Pydantic request/response models
 9. app/api/deps.py (update)                   — get_current_user, require_admin
10. app/api/v1/auth.py                         — register, login, refresh endpoints
11. app/api/v1/users.py                        — user CRUD endpoints
12. app/api/v1/router.py (update)              — include auth + users routers
13. tests/integration/test_auth_api.py         — 14 integration tests
14. tests/integration/test_users_api.py        — 18 integration tests
```

---

## Step 10: Acceptance Criteria

Phase 2 is complete when:

- ✅ `poetry run pytest -v` — all ~50 new tests pass (18 unit + 32 integration)
- ✅ `poetry run pytest --cov` — coverage >= 85% (existing coverage maintained)
- ✅ `POST /v1/auth/register` — returns 201 with user profile, enforces uniqueness
- ✅ `POST /v1/auth/login` — returns JWT pair, rejects bad credentials/inactive users
- ✅ `POST /v1/auth/refresh` — rotates tokens, rejects invalid/expired tokens
- ✅ `GET /v1/users/me` — returns authenticated user profile
- ✅ `PATCH /v1/users/me` — updates own profile, enforces uniqueness
- ✅ `PATCH /v1/users/me/password` — changes password, validates current
- ✅ `GET /v1/users` — admin lists all users, non-admin gets 403
- ✅ `PATCH /v1/users/{id}/deactivate` — admin deactivates (but not self)
- ✅ `PATCH /v1/users/{id}/reactivate` — admin reactivates
- ✅ All password errors use generic "Invalid credentials" message (no user enumeration)
- ✅ Token expiry returns 401, not 500
- ✅ Coverage never drops below 85%
