#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
px4_dir="${repo_root}/third_party/PX4-Autopilot"

if [[ ! -d "${px4_dir}/.git" ]]; then
  git clone --branch v1.18.0 --recursive https://github.com/PX4/PX4-Autopilot.git "${px4_dir}"
fi

actual_version="$(git -C "${px4_dir}" describe --tags --exact-match 2>/dev/null || true)"
if [[ "${actual_version}" != "v1.18.0" ]]; then
  echo "Expected PX4 v1.18.0 in ${px4_dir}; found '${actual_version:-untagged checkout}'." >&2
  exit 1
fi

cd "${px4_dir}"
make px4_sitl gz_x500
