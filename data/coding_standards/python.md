# Python Coding Standards

## General

- Use type hints on all public functions.
- Maximum function length: 50 lines.
- Prefer composition over inheritance.

## Security

- Never log secrets, tokens, or PII.
- Use parameterized queries; no string interpolation in SQL.
- Validate all external input at API boundaries.

## Testing

- All business logic changes require unit tests.
- Use pytest fixtures from `conftest.py`.
- Mock external HTTP calls with `httpx` test transport.

## Error Handling

- Raise specific exceptions; avoid bare `except`.
- Return structured error responses from APIs.
