# Contributing to TrustCircle

Thank you for your interest in contributing to TrustCircle! This guide will help you get started.

---

## 🚀 Getting Started

### 1. Fork & Clone

```bash
git clone https://github.com/your-username/TrustCircle.git
cd TrustCircle
```

### 2. Set Up the Development Environment

**Backend:**
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # macOS/Linux
pip install -r requirements.txt
```

**Flutter:**
```bash
cd mobile
flutter pub get
```

### 3. Verify Everything Works

```bash
# Backend tests
cd backend && python -m pytest tests/ -v

# Flutter analysis
cd mobile && flutter analyze
```

---

## 📁 Project Structure

| Directory | Description | Language |
|-----------|-------------|---------|
| `backend/` | FastAPI REST + WebSocket server | Python |
| `mobile/` | Flutter cross-platform app | Dart |
| `docs/` | Project documentation | Markdown |

See [README.md](README.md) for the full directory layout.

---

## 🔀 Branch Strategy

| Branch | Purpose |
|--------|---------|
| `main` | Stable production-ready code |
| `develop` | Integration branch for features |
| `feature/*` | Individual feature branches |
| `fix/*` | Bug fix branches |
| `docs/*` | Documentation changes |

### Workflow

1. Create a feature branch from `main`
2. Make your changes
3. Run tests and linting
4. Submit a pull request

---

## 🧪 Testing

### Backend

```bash
cd backend
python -m pytest tests/ -v           # Run all tests
python -m pytest tests/ -v -k risk   # Run tests matching "risk"
```

**Test categories:**
- Risk engine threshold tests
- XAI fallback report schema tests
- REST API endpoint tests
- WebSocket streaming tests
- Scambaiting flow tests

### Flutter

```bash
cd mobile
flutter analyze              # Static analysis (must be 0 errors)
flutter test                 # Unit tests
flutter test --coverage      # With coverage report
```

---

## 📝 Code Style

### Python (Backend)

- Follow **PEP 8** style guide
- Use **type hints** for all function signatures
- Docstrings for all public functions (Google style)
- Maximum line length: 120 characters
- Import order: stdlib → third-party → local (`from .. import`)

### Dart (Flutter)

- Follow the official [Dart style guide](https://dart.dev/guides/language/effective-dart/style)
- Use `flutter analyze` — zero warnings required
- Use `const` constructors wherever possible
- Feature-first directory organization
- Riverpod for all mutable state

---

## 🌐 Localization (i18n)

When adding new user-facing strings:

1. Add entries to `mobile/lib/core/localization/app_strings.dart`
2. Always provide **both** `zh-TW` and `en-US` translations
3. Use the `{placeholder}` syntax for dynamic values
4. Follow Taiwan judicial terminology conventions:

| ✅ Correct | ❌ Incorrect | Notes |
|-----------|-------------|-------|
| 地檢署 | 公安局 | Taiwan District Prosecutors Office |
| 監管帳戶 | 安全帳戶 | Asset Custody Account |
| 偵查不公開 | 保密調查 | CCP Art. 245 |
| 拘提 | 逮捕 | Judicial Arrest |

---

## 🐛 Reporting Bugs

Please include:

1. **Description** — What happened vs. what you expected
2. **Steps to reproduce** — Minimal steps to trigger the bug
3. **Environment** — OS, Flutter version, Python version
4. **Screenshots / logs** — If applicable

---

## 💡 Feature Requests

When proposing new features:

1. Check existing issues to avoid duplicates
2. Describe the **use case** (not just the solution)
3. Consider the **spec compliance** — reference the relevant section of `trustcircle_master_specification.md`
4. Note any **i18n implications** (new strings needed?)

---

## ✅ Pull Request Checklist

Before submitting a PR:

- [ ] Code follows the style guidelines
- [ ] All existing tests pass (`pytest` and `flutter analyze`)
- [ ] New features include tests
- [ ] New user-facing strings have both zh-TW and en-US translations
- [ ] Documentation updated if needed
- [ ] No secrets or API tokens in the code
- [ ] Commit messages follow conventional format (e.g., `feat:`, `fix:`, `docs:`)

---

## 📋 Commit Message Convention

```
type(scope): short description

Longer description if needed.

Refs: #issue-number
```

**Types:** `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`

**Examples:**
```
feat(risk-engine): add TILA support for English tone analysis
fix(flutter): resolve null check in family shield provider
docs(api): add WebSocket lifecycle diagram
```

---

Thank you for contributing to TrustCircle! 🛡️
