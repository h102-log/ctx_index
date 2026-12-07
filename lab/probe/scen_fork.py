# Agent compaction check for a fork: with the fork gate on, the Agent tool with subagent_type "fork" forks the conversation;
# the fork gets its task in a <fork-boilerplate> message and compacts like scen_agent.py's agent.
# Needs a freshly started mock whose request log is .run/out/fork/requests.jsonl. Lab tooling; not part of the deliverable.
from scen_agent import ENV as _ENV, ARGS, wait_for_agent

ENV = dict(_ENV, CLAUDE_CODE_FORK_SUBAGENT="1")     # the fork gate; without it a -p run offers no fork

STEPS = [
    "FK1 결제 모듈 점검을 시작합니다. 일반 질문입니다.",
    "[[AGENTFORK]] FK2 포크한 에이전트에게 긴 점검 작업을 맡겨줘",
    lambda: wait_for_agent("fork"),
    "FK3 포크 작업 이후의 일반 질문입니다",
    "/compact",
    "FK5 압축 이후 질문입니다",
]
