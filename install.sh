#!/bin/bash
# ===================================================================
# install.sh — Video Summary Skill 安裝腳本
# 支援：macOS (Apple Silicon / Intel)、Linux (Ubuntu/Debian/CentOS)
# 用法：bash install.sh [安裝目錄]
#   預設安裝目錄：$HOME/Developer/videoSummary
# ===================================================================

set -e

# ── 顏色輸出 ─────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
info()    { echo -e "${BLUE}[INFO]${NC} $1"; }
success() { echo -e "${GREEN}[OK]${NC}   $1"; }
warn()    { echo -e "${YELLOW}[WARN]${NC} $1"; }
error()   { echo -e "${RED}[ERR]${NC}  $1"; exit 1; }

# ── 基本變數 ──────────────────────────────────────────────────────────
INSTALL_DIR="${1:-$HOME/Developer/videoSummary}"
SKILL_SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLAUDE_COMMANDS_DIR="$HOME/.claude/commands"
OS="$(uname -s)"

echo ""
echo "╔══════════════════════════════════════════════════════╗"
echo "║       Video Summary Skill — Installer               ║"
echo "╠══════════════════════════════════════════════════════╣"
echo "║  安裝目錄：${INSTALL_DIR}"
echo "║  作業系統：${OS}"
echo "╚══════════════════════════════════════════════════════╝"
echo ""

# ── Step 1：建立安裝目錄 ──────────────────────────────────────────────
info "建立安裝目錄..."
mkdir -p "${INSTALL_DIR}/scripts" "${INSTALL_DIR}/tmp"
success "目錄建立完成：${INSTALL_DIR}"

# ── Step 2：複製腳本 ──────────────────────────────────────────────────
info "複製處理腳本..."
cp -r "${SKILL_SOURCE_DIR}/scripts/"* "${INSTALL_DIR}/scripts/"
cp "${SKILL_SOURCE_DIR}/process_video.sh" "${INSTALL_DIR}/"
chmod +x "${INSTALL_DIR}/process_video.sh" "${INSTALL_DIR}/scripts/"*.sh
success "腳本複製完成"

# ── Step 3：安裝 Claude Code skill ────────────────────────────────────
info "安裝 Claude Code skill..."
mkdir -p "${CLAUDE_COMMANDS_DIR}"
cp "${SKILL_SOURCE_DIR}/skill/video-summary.md" "${CLAUDE_COMMANDS_DIR}/"
success "Skill 已安裝至 ${CLAUDE_COMMANDS_DIR}/video-summary.md"

# ── Step 4：確認 ffmpeg ───────────────────────────────────────────────
info "確認 ffmpeg..."
if command -v ffmpeg &>/dev/null; then
    success "ffmpeg 已安裝：$(ffmpeg -version 2>&1 | head -1)"
else
    warn "ffmpeg 未安裝，嘗試安裝..."
    if [[ "$OS" == "Darwin" ]]; then
        command -v brew &>/dev/null || error "請先安裝 Homebrew: https://brew.sh"
        brew install ffmpeg
    elif command -v apt-get &>/dev/null; then
        sudo apt-get update && sudo apt-get install -y ffmpeg
    elif command -v yum &>/dev/null; then
        sudo yum install -y ffmpeg || warn "請手動安裝 ffmpeg"
    fi
    success "ffmpeg 安裝完成"
fi

# ── Step 5：確認 Python 3.10+ ─────────────────────────────────────────
info "確認 Python 版本..."
PYTHON=""
for cmd in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$cmd" &>/dev/null; then
        VER=$($cmd -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
        MAJOR=$(echo $VER | cut -d. -f1)
        MINOR=$(echo $VER | cut -d. -f2)
        if [ "$MAJOR" -ge 3 ] && [ "$MINOR" -ge 10 ]; then
            PYTHON="$cmd"
            break
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    warn "找不到 Python 3.10+，嘗試安裝..."
    if [[ "$OS" == "Darwin" ]]; then
        brew install python@3.13
        PYTHON="python3.13"
    elif command -v apt-get &>/dev/null; then
        sudo apt-get install -y python3.11 python3.11-venv
        PYTHON="python3.11"
    else
        error "請手動安裝 Python 3.10+（https://www.python.org）"
    fi
fi
success "使用 Python：$PYTHON ($($PYTHON --version))"

# ── Step 6：建立 venv 與安裝 Python 套件 ─────────────────────────────
info "建立 Python 虛擬環境..."
if [ -d "${INSTALL_DIR}/.venv" ]; then
    warn ".venv 已存在，略過建立（如需重建請刪除後重新執行）"
else
    $PYTHON -m venv "${INSTALL_DIR}/.venv"
    success "虛擬環境建立完成"
fi

info "安裝 Python 套件（首次需下載，請耐心等待）..."
source "${INSTALL_DIR}/.venv/bin/activate"
pip install --quiet --upgrade pip

# PyTorch（CPU only，避免 CUDA 相依性問題）
info "  安裝 PyTorch..."
pip install --quiet torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu

# WhisperX
info "  安裝 WhisperX..."
pip install --quiet git+https://github.com/m-bain/whisperx.git

# 其他套件
info "  安裝其他套件..."
pip install --quiet requests Pillow

# 驗證
python3 -c "import whisperx; print('WhisperX OK')" && success "WhisperX 安裝驗證成功"

# ── Step 7：確認 Ollama ───────────────────────────────────────────────
info "確認 Ollama（Vision 模型用）..."
if command -v ollama &>/dev/null; then
    success "Ollama 已安裝：$(ollama --version 2>&1 | head -1)"
else
    warn "Ollama 未安裝，嘗試安裝..."
    if [[ "$OS" == "Darwin" ]]; then
        brew install ollama
    else
        curl -fsSL https://ollama.ai/install.sh | sh
    fi
    success "Ollama 安裝完成"
fi

# 確認 Ollama 服務是否執行中
if curl -s http://localhost:11434/api/tags &>/dev/null; then
    success "Ollama 服務運作中"
else
    info "啟動 Ollama 服務..."
    ollama serve &>/dev/null &
    sleep 3
fi

# 確認 Vision 模型
info "確認 Vision 模型（llama3.2-vision 或 moondream）..."
MODELS=$(curl -s http://localhost:11434/api/tags | python3 -c "import sys,json; [print(m['name']) for m in json.load(sys.stdin).get('models',[])]" 2>/dev/null)
if echo "$MODELS" | grep -q "llama3.2-vision"; then
    success "Vision 模型已就緒：llama3.2-vision"
elif echo "$MODELS" | grep -q "moondream"; then
    success "Vision 模型已就緒：moondream"
    # 確認 script 04 使用 moondream
    sed -i.bak 's/VISION_MODEL = "llama3.2-vision"/VISION_MODEL = "moondream"/' "${INSTALL_DIR}/scripts/04_describe_screenshots.py"
else
    warn "無 Vision 模型，下載 llama3.2-vision（~8GB）..."
    warn "若網路慢可改用較小的 moondream（~1.7GB）："
    warn "  ollama pull moondream"
    warn "  並修改 scripts/04_describe_screenshots.py 中的 VISION_MODEL"
    read -p "是否現在下載 llama3.2-vision？[y/N] " PULL_MODEL
    if [[ "$PULL_MODEL" =~ ^[Yy]$ ]]; then
        ollama pull llama3.2-vision
        success "llama3.2-vision 下載完成"
    else
        warn "跳過，請稍後手動執行：ollama pull llama3.2-vision"
        warn "或下載較輕量的替代方案：ollama pull moondream"
    fi
fi

# ── Step 8：設定環境變數 ──────────────────────────────────────────────
info "設定環境變數..."
SHELL_RC=""
if [[ "$SHELL" == *"zsh"* ]]; then
    SHELL_RC="$HOME/.zshrc"
elif [[ "$SHELL" == *"bash"* ]]; then
    SHELL_RC="$HOME/.bashrc"
fi

if [ -n "$SHELL_RC" ]; then
    if ! grep -q "VIDEO_SUMMARY_DIR" "$SHELL_RC"; then
        echo "" >> "$SHELL_RC"
        echo "# Video Summary Skill" >> "$SHELL_RC"
        echo "export VIDEO_SUMMARY_DIR=\"${INSTALL_DIR}\"" >> "$SHELL_RC"
        success "已將 VIDEO_SUMMARY_DIR 加入 ${SHELL_RC}"
    else
        warn "VIDEO_SUMMARY_DIR 已存在於 ${SHELL_RC}，略過"
    fi
fi

# ── 完成 ──────────────────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════════════════╗"
echo "║                  安裝完成！                         ║"
echo "╠══════════════════════════════════════════════════════╣"
echo "║  安裝目錄：${INSTALL_DIR}"
echo "║  Skill：~/.claude/commands/video-summary.md"
echo "╚══════════════════════════════════════════════════════╝"
echo ""
echo "使用方式（在 Claude Code 中）："
echo "  /video-summary /path/to/video.mkv"
echo ""
echo "注意事項："
echo "  1. 首次執行 Step 2 會下載 Whisper large-v3 模型（~3GB）"
echo "  2. 若需 Speaker Diarization：export HF_TOKEN='hf_your_token'"
echo "  3. 請重新開啟 terminal 讓環境變數生效"
echo ""
