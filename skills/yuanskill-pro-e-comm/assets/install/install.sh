#!/bin/bash
# 把一个 Skill 文件夹装到 Codex（~/.agents/skills）和 Claude Code（~/.claude/skills）的个人目录。
# 用法：bash install.sh <Skill 文件夹路径>
# 已有同名旧版时，先备份成 <名字>-backup-YYYYMMDD-HHMM，再复制新版。
set -euo pipefail
SRC="${1:?用法：bash install.sh <Skill 文件夹路径>}"
SRC="$(cd "$SRC" && pwd)"
NAME="$(basename "$SRC")"
[ -f "$SRC/SKILL.md" ] || { echo "❌ $SRC 里没有 SKILL.md，不是 Skill 文件夹"; exit 1; }
STAMP="$(date +%Y%m%d-%H%M%S)"
for ROOT in "$HOME/.agents/skills" "$HOME/.claude/skills"; do
  mkdir -p "$ROOT"
  DST="$ROOT/$NAME"
  if [ -e "$DST" ] || [ -L "$DST" ]; then
    BAK="$ROOT/../skills-backup/$NAME-backup-$STAMP"
    N=1; while [ -e "$BAK" ]; do BAK="$ROOT/../skills-backup/$NAME-backup-$STAMP-$N"; N=$((N+1)); done
    mkdir -p "$ROOT/../skills-backup"
    mv "$DST" "$BAK"
    echo "旧版已备份到 $BAK"
  fi
  cp -R "$SRC" "$DST"
  find "$DST" -name "__pycache__" -type d -prune -exec rm -rf {} +
  echo "✅ 已装到 $DST"
done
echo "装完请重启 Codex / Claude Code。Codex 里用 \$$NAME 调用，Claude Code 里用 /$NAME 调用。"
