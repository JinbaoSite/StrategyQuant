#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
umask 077
export TZ=Asia/Shanghai
mkdir -p .live
running() { ! flock -n live.lock true; }
combined() {
  running && ! flock -n .live/spxw.lock true &&
    [[ $(cat live.lock) == "$(cat .live/spxw.lock)" ]]
}
action=${1:-start}
case "$action" in
  start|wait|upgrade)
    opts=()
    if combined; then echo "三个策略共用 live.py PID $(cat live.lock)"; exit 0; fi
    if running; then
      if [[ $action != upgrade ]]; then
        echo "Gate 正在运行 PID $(cat live.lock)，尚未合并 SPXW。可在原主机运行 ./run.sh upgrade" >&2
        exit 1
      fi
      opts+=(--replace-gate "$(cat live.lock)")
    fi
    if ! flock -n .live/spxw.lock true; then
      echo "已有独立 SPXW 进程，保留原进程，未切换" >&2; exit 1
    fi
    nohup python3 -u live.py "${opts[@]}" </dev/null >>.live/console.log 2>&1 &
    pid=$!
    for n in {1..300}; do
      if combined && [[ $(cat live.lock) == "$pid" ]]; then
        echo "三个策略共用 live.py PID $pid，日志 .live/live.log"
        if [[ $action == wait ]]; then wait "$pid"; fi
        exit 0
      fi
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.1
    done
    echo "合并启动未确认，请检查 .live/console.log" >&2
    exit 1 ;;
  status)
    if running; then echo "Gate 正在运行 PID $(cat live.lock)"; tail -n 4 .live/live.log
    else echo "Gate 未运行"; fi
    ./spxw.sh status || exit 1
    if combined; then echo "三个策略共用 live.py PID $(cat live.lock)"
    else echo "尚未使用同一个常驻进程"; exit 1; fi ;;
  stop)
    if ! running; then echo "主进程未运行"; exit 0; fi
    pid=$(cat live.lock)
    [[ $pid =~ ^[1-9][0-9]*$ && $(readlink "/proc/$pid/cwd") == "$PWD" ]] && grep -zFxq live.py "/proc/$pid/cmdline" || exit 1
    kill -TERM "$pid"
    flock -w 10 live.lock true
    echo "主进程已停止" ;;
  *) echo "用法 ./run.sh [start|upgrade|status|stop|wait]" >&2; exit 2 ;;
esac
