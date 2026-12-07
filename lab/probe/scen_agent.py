# Agent compaction check: one foreground subagent auto-compacts inside its own loop; with the ctx-index hook (1.1.0+)
# its next request must hold the pointer to its first instruction, and it reads that file once.
# Needs mock_api.py (MOCK_SUB_TOKENS, request log at .run/out/agent/requests.jsonl) and the run_cli.sh passthrough of
# CLAUDE_CODE_AUTO_COMPACT_WINDOW. Judge the run with check_agent.py. Lab tooling; not part of the deliverable.
import json, os, time

P = os.path.dirname(os.path.abspath(__file__))
ENV = {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200000"}     # window source "env": auto-compaction starts at 167000 tokens
# LAB_DEBUG_FILE=<path> makes the CLI write its debug log there ("autocompact: tokens=... level=..." lines).
ARGS = ("--debug-file", os.environ["LAB_DEBUG_FILE"]) if os.environ.get("LAB_DEBUG_FILE") else ()
AGENT_TAG = " [agent]: the user asked"                   # mock_api.py marks the summary of an agent compaction


def wait_for_agent(name="agent", timeout=120.0):
    """Wait until the compacted agent has given its final answer (it may run in the background)."""
    path = os.environ.get("MOCK_LOG") or os.path.join(os.environ.get("CTX_LAB_RUN") or os.path.join(P, ".run"),
                                                      "out", name, "requests.jsonl")
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r.get("stop") == "end_turn" and AGENT_TAG in json.dumps(r.get("messages"), ensure_ascii=False):
                        return "agent finished %.0fs after the wait began" % (time.time() - t0)
        except OSError:
            pass
        time.sleep(1.0)
    return "agent not finished after %.0fs (see check_agent.py)" % timeout


STEPS = [
    "AC1 결제 모듈 점검을 시작합니다. 일반 질문입니다.",
    "[[AGENTCOMPACT]] AC2 서브에이전트에게 긴 점검 작업을 맡겨줘",
    wait_for_agent,
    "AC3 서브에이전트 작업 이후의 일반 질문입니다",
    "/compact",
    "AC5 압축 이후 질문입니다",
]
