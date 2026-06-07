import pytest

from app.core.exceptions import (
    AppException,
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
    UnauthorizedException,
    ValidationException,
)


class TestAppException:
    def test_default_values(self):
        exc = AppException()
        assert exc.status_code == 500
        assert exc.code == "internal_error"
        assert exc.detail == "Internal error"

    def test_custom_detail(self):
        exc = AppException(detail="Something went wrong")
        assert exc.detail == "Something went wrong"

    def test_str_method(self):
        exc = AppException(detail="test message")
        assert str(exc) == "test message"

    def test_is_exception_subclass(self):
        exc = AppException()
        assert isinstance(exc, Exception)


class TestNotFoundException:
    def test_default_values(self):
        exc = NotFoundException()
        assert exc.status_code == 404
        assert exc.code == "not_found"
        assert exc.detail == "Resource not found"

    def test_custom_detail(self):
        exc = NotFoundException(detail="Account not found")
        assert exc.detail == "Account not found"


class TestValidationException:
    def test_default_values(self):
        exc = ValidationException()
        assert exc.status_code == 422
        assert exc.code == "validation_error"
        assert exc.detail == "Validation error"


class TestUnauthorizedException:
    def test_default_values(self):
        exc = UnauthorizedException()
        assert exc.status_code == 401
        assert exc.code == "unauthorized"
        assert exc.detail == "Not authenticated"


class TestForbiddenException:
    def test_default_values(self):
        exc = ForbiddenException()
        assert exc.status_code == 403
        assert exc.code == "forbidden"
        assert exc.detail == "Forbidden"


class TestConflictException:
    def test_default_values(self):
        exc = ConflictException()
        assert exc.status_code == 409
        assert exc.code == "conflict"
        assert exc.detail == "Resource already exists"


class TestBadRequestException:
    def test_default_values(self):
        exc = BadRequestException()
        assert exc.status_code == 400
        assert exc.code == "bad_request"
        assert exc.detail == "Bad request"


class TestInheritance:
    def test_all_are_app_exceptions(self):
        assert isinstance(NotFoundException(), AppException)
        assert isinstance(ValidationException(), AppException)
        assert isinstance(UnauthorizedException(), AppException)
        assert isinstance(ForbiddenException(), AppException)
        assert isinstance(ConflictException(), AppException)
        assert isinstance(BadRequestException(), AppException)
