#!/bin/bash
set -e

echo "Verifying Zoro project tooling..."

# Python
if command -v python3 &> /dev/null; then
  PY_VERSION=$(python3 --version 2>&1)
  echo "✓ $PY_VERSION"
else
  echo "✗ Python 3 not found"
  exit 1
fi

# pip
if python3 -m pip --version &> /dev/null; then
  echo "✓ pip available"
else
  echo "✗ pip not available"
  exit 1
fi

# pytest
if python3 -m pytest --version &> /dev/null 2>&1; then
  echo "✓ pytest available"
else
  echo "⚠ pytest not installed. Run: pip install pytest pytest-asyncio"
fi

# ruff
if command -v ruff &> /dev/null; then
  echo "✓ ruff $(ruff --version 2>/dev/null)"
else
  echo "⚠ ruff not installed. Run: pip install ruff"
fi

# mypy
if command -v mypy &> /dev/null; then
  echo "✓ mypy available"
else
  echo "⚠ mypy not installed. Run: pip install mypy"
fi

# GitHub CLI
if command -v gh &> /dev/null; then
  if gh auth status &> /dev/null 2>&1; then
    echo "✓ GitHub CLI authenticated"
  else
    echo "⚠ GitHub CLI not authenticated. Run: gh auth login"
  fi
else
  echo "⚠ GitHub CLI not installed. Run: brew install gh"
fi

# iTerm2 check
if [ -d "/Applications/iTerm.app" ]; then
  echo "✓ iTerm2 installed"
else
  echo "✗ iTerm2 not found at /Applications/iTerm.app"
fi

echo ""
echo "Tooling verification complete!"
