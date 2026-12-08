# Agent compaction check through the Workflow tool: one workflow agent gets the same instruction and compacts.
# Needs "Workflow" and the Read rule in permissions.allow of the fake HOME settings, and a freshly started mock whose
# request log is .run/out/workflow/requests.jsonl. Lab tooling; not part of the deliverable.
from scen_agent import ENV, wait_for_agent

STEPS = [
    "WF1 일반 질문입니다",
    "[[WORKFLOW]] WF2 워크플로로 점검 작업을 돌려줘",
    lambda: wait_for_agent("workflow", 180.0),
    "/compact",
    "WF5 압축 이후 질문입니다",
]
