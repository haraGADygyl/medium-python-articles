#!/usr/bin/env python3
"""Give Claude Code a clock when the prompt sets a deadline.

UserPromptSubmit: if the prompt says "in N minutes", remember the start time and N.
PostToolUse / PostToolUseFailure: tell the model how much of the N minutes has passed.
"""
import json
import re
import sys
import tempfile
import time
from pathlib import Path

event = json.load(sys.stdin)
name = event["hook_event_name"]
state = Path(tempfile.gettempdir()) / f"claude-deadline-{event['session_id']}.json"

if name == "UserPromptSubmit":
    found = re.search(r"\bin (\d+) minutes?\b", event.get("prompt", ""))
    if found:
        state.write_text(json.dumps({"start": time.time(), "minutes": int(found.group(1))}))
elif state.exists():
    saved = json.loads(state.read_text())
    elapsed = (time.time() - saved["start"]) / 60
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": name,
        "additionalContext": f"Elapsed: {elapsed:.1f} of {saved['minutes']} minutes.",
    }}))
