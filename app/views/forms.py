"""Tiny form helpers: read, trim and check fields from request.form."""

from flask import request


class FormErrors(dict):
    """Field name -> error message. Empty means the form is valid."""


def text_field(name: str, errors: FormErrors, *, required: bool = False, max_len: int = 0) -> str:
    value = request.form.get(name, "").strip()
    if required and not value:
        errors[name] = "This field is required."
    elif max_len and len(value) > max_len:
        errors[name] = f"Use at most {max_len} characters."
    return value


def choice_field(name: str, choices: tuple[str, ...], errors: FormErrors, default: str) -> str:
    value = request.form.get(name, default)
    if value not in choices:
        errors[name] = "Pick one of: " + ", ".join(choices)
    return value
