class AppException(Exception):
    def __init__(self, detail: str = "Internal error", status_code: int = 500, code: str = "internal_error"):
        self.detail = detail
        self.status_code = status_code
        self.code = code
        super().__init__(detail)

    def __str__(self):
        return self.detail


class NotFoundException(AppException):
    def __init__(self, detail: str = "Resource not found"):
        super().__init__(detail=detail, status_code=404, code="not_found")


class ValidationException(AppException):
    def __init__(self, detail: str = "Validation error"):
        super().__init__(detail=detail, status_code=422, code="validation_error")


class UnauthorizedException(AppException):
    def __init__(self, detail: str = "Not authenticated"):
        super().__init__(detail=detail, status_code=401, code="unauthorized")


class ForbiddenException(AppException):
    def __init__(self, detail: str = "Forbidden"):
        super().__init__(detail=detail, status_code=403, code="forbidden")


class ConflictException(AppException):
    def __init__(self, detail: str = "Resource already exists"):
        super().__init__(detail=detail, status_code=409, code="conflict")


class BadRequestException(AppException):
    def __init__(self, detail: str = "Bad request"):
        super().__init__(detail=detail, status_code=400, code="bad_request")
