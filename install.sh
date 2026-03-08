#!/bin/bash
set -e

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

ok()   { echo -e "  ${GREEN}✓${NC} $1"; }
warn() { echo -e "  ${YELLOW}⚠${NC} $1"; }
fail() { echo -e "  ${RED}✗${NC} $1"; }
info() { echo -e "  $1"; }

ZORO_DIR="$HOME/zoro"
SCRIPTS_DIR="$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/ZoroAgent"
UPDATE_MODE=false

if [[ "$1" == "--update" ]]; then
    UPDATE_MODE=true
fi

echo ""
echo "  ╔══════════════════════════════════════╗"
echo "  ║         ZORO INSTALLER v1.0          ║"
echo "  ║   The Claude Code King. One brain.   ║"
echo "  ╚══════════════════════════════════════╝"
echo ""

# --- Step 1: Check prerequisites ---
echo "Checking prerequisites..."

# macOS
if [[ "$(uname)" != "Darwin" ]]; then
    fail "Zoro only runs on macOS (iTerm2 requirement). Aborting."
    exit 1
fi
ok "macOS detected"

# iTerm2
if [ ! -d "/Applications/iTerm.app" ]; then
    fail "iTerm2 not found. Please install iTerm2 from https://iterm2.com"
    exit 1
fi
ok "iTerm2 installed"

# Python 3.10+
if command -v python3 &> /dev/null; then
    PY_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
    PY_MAJOR=$(echo "$PY_VERSION" | cut -d. -f1)
    PY_MINOR=$(echo "$PY_VERSION" | cut -d. -f2)
    if [ "$PY_MAJOR" -ge 3 ] && [ "$PY_MINOR" -ge 10 ]; then
        ok "Python $PY_VERSION detected"
    else
        fail "Python 3.10+ required, found $PY_VERSION"
        if command -v brew &> /dev/null; then
            read -p "  Install Python 3.12 via Homebrew? (y/n) " -n 1 -r
            echo
            if [[ $REPLY =~ ^[Yy]$ ]]; then
                brew install python@3.12
                ok "Python 3.12 installed"
            else
                exit 1
            fi
        else
            fail "Install Python 3.10+ and try again."
            exit 1
        fi
    fi
else
    fail "Python 3 not found."
    if command -v brew &> /dev/null; then
        read -p "  Install Python 3.12 via Homebrew? (y/n) " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            brew install python@3.12
        else
            exit 1
        fi
    else
        fail "Install Python 3.10+ and Homebrew, then try again."
        exit 1
    fi
fi

# Claude Code
if command -v claude &> /dev/null; then
    ok "Claude Code detected"
else
    warn "Claude Code not found on PATH"
    read -p "  Install Claude Code? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        npm install -g @anthropic-ai/claude-code
        ok "Claude Code installed"
    else
        warn "Skipping Claude Code install — you'll need it for sessions"
    fi
fi

# --- Step 2: Check iTerm2 Python API ---
echo ""
echo "Checking iTerm2 Python API..."
ITERM_PLIST="$HOME/Library/Preferences/com.googlecode.iterm2.plist"
if [ -f "$ITERM_PLIST" ]; then
    API_ENABLED=$(defaults read com.googlecode.iterm2 EnableAPIServer 2>/dev/null || echo "0")
    if [ "$API_ENABLED" = "1" ]; then
        ok "iTerm2 Python API enabled"
    else
        warn "iTerm2 Python API not enabled"
        echo "  Please enable it: iTerm2 → Preferences → General → Magic → Enable Python API"
        read -p "  Press Enter when done..." -r
    fi
else
    warn "Cannot verify iTerm2 API status. Ensure it's enabled in Preferences."
fi

# --- Step 3: Create directory structure ---
echo ""
echo "Setting up directory structure..."

# Copy source to ~/zoro if not already there
if [ ! -d "$ZORO_DIR" ] || [ "$UPDATE_MODE" = true ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    mkdir -p "$ZORO_DIR"

    # Copy source files
    for dir in core brain web; do
        mkdir -p "$ZORO_DIR/$dir"
        cp -r "$SCRIPT_DIR/$dir/"* "$ZORO_DIR/$dir/" 2>/dev/null || true
    done
    cp "$SCRIPT_DIR/zoro.py" "$ZORO_DIR/zoro.py"
    cp "$SCRIPT_DIR/zoro_main.py" "$ZORO_DIR/zoro_main.py"
    cp "$SCRIPT_DIR/pyproject.toml" "$ZORO_DIR/pyproject.toml"

    # Copy skills
    mkdir -p "$ZORO_DIR/skills"
    if [ -d "$SCRIPT_DIR/skills" ]; then
        cp -r "$SCRIPT_DIR/skills/"* "$ZORO_DIR/skills/" 2>/dev/null || true
    fi

    ok "Source files copied to $ZORO_DIR"
else
    ok "Directory exists: $ZORO_DIR"
fi

# --- Step 4: Set up iTerm2 Full Environment script ---
echo ""
echo "Setting up iTerm2 AutoLaunch script..."
mkdir -p "$SCRIPTS_DIR"

# Create entry point that symlinks to our script
cat > "$SCRIPTS_DIR/ZoroAgent.py" << 'ENTRY'
#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path.home() / "zoro"))
exec(open(str(Path.home() / "zoro" / "zoro.py")).read())
ENTRY

# Create setup.cfg for dependencies
cat > "$SCRIPTS_DIR/setup.cfg" << 'SETUP'
[iterm2]
dependencies = anthropic
    fastapi
    uvicorn
    httpx
    aiosqlite
    websockets
SETUP

ok "AutoLaunch script created"

# --- Step 5: Install Python dependencies ---
echo ""
echo "Installing Python dependencies..."
pip3 install anthropic fastapi uvicorn httpx aiosqlite websockets 2>&1 | tail -1
ok "Dependencies installed"

# --- Step 6: Interactive config (skip in update mode) ---
if [ "$UPDATE_MODE" = false ] && [ ! -f "$ZORO_DIR/access.txt" ]; then
    echo ""
    echo "Configuring Zoro..."
    echo ""

    # Anthropic key
    read -p "  Paste your Anthropic API key: " -r ANTHROPIC_KEY
    echo ""

    # Provider selection
    echo "  Which ticket providers do you use?"
    echo "    1) Asana"
    echo "    2) Monday.com"
    echo "    3) GitHub Issues"
    echo "    4) Multiple (configure manually later)"
    read -p "  Selection (1-4): " -r PROVIDER_CHOICE
    echo ""

    # Start building access.txt
    ACCESS_CONTENT=""

    case $PROVIDER_CHOICE in
        1)
            read -p "  Asana Personal Access Token: " -r ASANA_TOKEN
            echo ""
            # Try to auto-detect user/workspace
            ASANA_ME=$(curl -s -H "Authorization: Bearer $ASANA_TOKEN" "https://app.asana.com/api/1.0/users/me" 2>/dev/null)
            ASANA_GID=$(echo "$ASANA_ME" | python3 -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('gid',''))" 2>/dev/null || echo "")
            ASANA_WS=$(echo "$ASANA_ME" | python3 -c "import sys,json; ws=json.load(sys.stdin).get('data',{}).get('workspaces',[]); print(ws[0]['gid'] if ws else '')" 2>/dev/null || echo "")
            if [ -n "$ASANA_GID" ]; then
                ok "Asana connected (user GID: $ASANA_GID, workspace: $ASANA_WS)"
            else
                warn "Could not auto-detect Asana user. You'll need to fill in GIDs manually."
                ASANA_GID="FILL_IN"
                ASANA_WS="FILL_IN"
            fi
            ACCESS_CONTENT="${ACCESS_CONTENT}[provider:asana]
personal_access_token = $ASANA_TOKEN
my_user_gid = $ASANA_GID
workspace_gid = $ASANA_WS

"
            ;;
        2)
            read -p "  Monday.com API Token: " -r MONDAY_TOKEN
            read -p "  Monday.com User ID: " -r MONDAY_UID
            echo ""
            ACCESS_CONTENT="${ACCESS_CONTENT}[provider:monday]
api_token = $MONDAY_TOKEN
my_user_id = $MONDAY_UID

"
            ;;
        3)
            read -p "  GitHub PAT (or press Enter to use 'gh auth token'): " -r GH_TOKEN
            if [ -z "$GH_TOKEN" ] && command -v gh &> /dev/null; then
                GH_TOKEN=$(gh auth token 2>/dev/null || echo "")
            fi
            GH_USER=$(curl -s -H "Authorization: Bearer $GH_TOKEN" "https://api.github.com/user" 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin).get('login',''))" 2>/dev/null || echo "")
            if [ -n "$GH_USER" ]; then
                ok "GitHub connected (user: $GH_USER)"
            else
                warn "Could not detect GitHub user. Fill in username manually."
                GH_USER="FILL_IN"
            fi
            ACCESS_CONTENT="${ACCESS_CONTENT}[provider:github]
token = $GH_TOKEN
username = $GH_USER

"
            ;;
        *)
            info "You can configure providers later in ~/zoro/access.txt"
            ;;
    esac

    # Session discovery
    echo ""
    echo "  Session setup (you can add more later in access.txt):"
    echo ""

    SESSIONS=""
    while true; do
        read -p "  Add a session? (name or 'done'): " -r SESSION_NAME
        if [ "$SESSION_NAME" = "done" ] || [ -z "$SESSION_NAME" ]; then
            break
        fi
        read -p "    Repo path [$HOME/projects/$SESSION_NAME]: " -r REPO_PATH
        REPO_PATH="${REPO_PATH:-$HOME/projects/$SESSION_NAME}"
        read -p "    Provider (asana/monday/github): " -r SESS_PROVIDER
        read -p "    Project/Board/Repo ID(s): " -r PROJ_IDS
        read -p "    Description: " -r DESCRIPTION
        echo ""

        SESSIONS="${SESSIONS}[session:$SESSION_NAME]
repo_path = $REPO_PATH
provider = $SESS_PROVIDER
project_ids = $PROJ_IDS
description = $DESCRIPTION

"
    done

    # Write access.txt
    cat > "$ZORO_DIR/access.txt" << ACCESSEOF
${SESSIONS}${ACCESS_CONTENT}[zoro]
anthropic_api_key = $ANTHROPIC_KEY
web_port = 7070
poll_interval_seconds = 120

[brain]
model = claude-sonnet-4-6
max_tokens = 4096
system_prompt = You are Zoro, an autonomous engineering manager. You are direct, precise, and ship-focused.
review_style = balanced
comment_style = concise
show_reasoning = false
ACCESSEOF

    ok "Config written to $ZORO_DIR/access.txt"
else
    if [ "$UPDATE_MODE" = true ]; then
        ok "Preserving existing access.txt"
    elif [ -f "$ZORO_DIR/access.txt" ]; then
        ok "access.txt already exists"
    fi
fi

# --- Step 7: Validate ---
echo ""
echo "Validating installation..."

# Check Python imports
python3 -c "import anthropic; import fastapi; import aiosqlite" 2>/dev/null && ok "Python dependencies importable" || warn "Some dependencies missing"

# Check API keys if access.txt exists
if [ -f "$ZORO_DIR/access.txt" ]; then
    ANTHRO_KEY=$(python3 -c "
import configparser
c = configparser.ConfigParser()
c.read('$ZORO_DIR/access.txt')
print(c.get('zoro', 'anthropic_api_key', fallback=''))
" 2>/dev/null)
    if [ -n "$ANTHRO_KEY" ] && [ "$ANTHRO_KEY" != "FILL_IN" ]; then
        ok "Anthropic API key configured"
    else
        warn "Anthropic API key not set"
    fi
fi

# Summary
echo ""
echo "  ╔══════════════════════════════════════╗"
echo "  ║       INSTALLATION COMPLETE          ║"
echo "  ╚══════════════════════════════════════╝"
echo ""
echo "  Zoro home:     $ZORO_DIR"
echo "  Config:        $ZORO_DIR/access.txt"
echo "  AutoLaunch:    $SCRIPTS_DIR"
echo "  Cockpit:       http://localhost:7070"
echo ""
echo "  To start now:  iTerm2 → Scripts → ZoroAgent"
echo "  Auto-starts on next iTerm2 restart."
echo ""
echo "  To update:     cd $(dirname "${BASH_SOURCE[0]}") && bash install.sh --update"
echo ""
