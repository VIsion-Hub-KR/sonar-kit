#!/bin/bash
# 만드는 중인 앱을 엽니다 (Mac). 받아 둔 패키지만 씁니다.
cd "$(dirname "$0")" || exit 1
if [ ! -f app/pyproject.toml ]; then echo "아직 앱이 없습니다. P2까지 진행해 주세요."; read -r -p "Enter를 누르면 닫습니다." _; exit 1; fi
# Apple Silicon Mac에서 Intel용 Python이 잡히지 않게 합니다
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ] && export UV_PYTHON=cpython-3.12-macos-aarch64-none
export UV_OFFLINE=1 UV_FROZEN=1
UV="$(command -v uv)"
[ -z "$UV" ] && UV="$HOME/.local/bin/uv"
if ! "$UV" run --project app python -m lecture_helper; then
  echo "앱이 오류로 끝났습니다. 위 내용을 Codex에 알려 주세요."
  read -r -p "Enter를 누르면 닫습니다." _
fi
