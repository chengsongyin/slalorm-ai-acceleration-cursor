# TypeScript Coding Standards

## General

- Use strict TypeScript (`strict: true`).
- Prefer `const` over `let`; never use `var`.
- Export types alongside implementations.

## Testing

- Use Vitest for unit tests.
- Place tests in `tests/` mirroring `src/` structure.
- Mock HTTP with MSW or Vitest mocks.

## Security

- Sanitize user input before rendering HTML.
- Never use `eval()` or `innerHTML` with untrusted data.
