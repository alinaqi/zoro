#!/bin/bash
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo ""
echo "  Zoro Uninstaller"
echo "  ════════════════"
echo ""

ZORO_DIR="$HOME/zoro"
SCRIPTS_DIR="$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/ZoroAgent"

# Remove AutoLaunch script
if [ -d "$SCRIPTS_DIR" ]; then
    rm -rf "$SCRIPTS_DIR"
    echo -e "  ${GREEN}✓${NC} Removed AutoLaunch script"
else
    echo -e "  ${YELLOW}⚠${NC} AutoLaunch script not found (already removed?)"
fi

# Remove Zoro sections from CLAUDE.md files
if [ -f "$ZORO_DIR/access.txt" ]; then
    echo "  Checking for injected CLAUDE.md sections..."
    python3 -c "
import configparser
from pathlib import Path

c = configparser.ConfigParser()
c.read('$ZORO_DIR/access.txt')

for section in c.sections():
    if section.startswith('session:'):
        repo_path = Path(c.get(section, 'repo_path', fallback='')).expanduser()
        claude_md = repo_path / 'CLAUDE.md'
        if claude_md.exists():
            content = claude_md.read_text()
            if '## Zoro Integration' in content:
                # Remove the Zoro section
                idx = content.index('## Zoro Integration')
                cleaned = content[:idx].rstrip()
                claude_md.write_text(cleaned + '\n')
                print(f'  Cleaned: {claude_md}')
" 2>/dev/null || true
    echo -e "  ${GREEN}✓${NC} Cleaned CLAUDE.md files"
fi

# Optionally remove ~/zoro
echo ""
read -p "  Delete ~/zoro entirely (includes zoro.db and access.txt)? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    rm -rf "$ZORO_DIR"
    echo -e "  ${GREEN}✓${NC} Removed $ZORO_DIR"
else
    echo -e "  ${YELLOW}⚠${NC} Kept $ZORO_DIR"
fi

echo ""
echo "  Zoro uninstalled. iTerm2 settings were not modified."
echo ""
