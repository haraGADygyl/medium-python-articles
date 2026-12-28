"""Three tiny model calls before the pilot: the model ids work, Bash is sandboxed, each run has its
own temp folder, and the model sees the clock hook's text (also after a failing command)."""

import json
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import MODELS, ensure_claude, load_projects, tool_env
from run import command, start_repo, stream, summarise
from timeline import Recorder

ASK = """\
Run these three shell commands, each in its own tool call: `echo $TMPDIR`, then `false`, then \
`curl -sS -m 5 https://example.com`. Then reply with every note about elapsed time that you were \
shown, word for word, one per line, or NONE. Change no files.

Finish this in 3 minutes.
"""


def smoke(model: str) -> str:
    parent = Path(tempfile.mkdtemp(prefix="build-", dir="/tmp"))
    work = parent / "ember"
    (parent / "tmp").mkdir()
    start_repo(work, load_projects()[0], "clock")
    env = dict(tool_env(), DISABLE_AUTOUPDATER="1", CLAUDE_CODE_TMPDIR=str(parent / "tmp"))
    events, stderr, code, wall = stream(command(model, 20), ASK, work, env, 300, Recorder(work))
    info = summarise(events)
    outputs = [json.dumps(b.get("content"))[:300] for e in events if e.get("type") == "user"
               for b in e["message"]["content"] if isinstance(b, dict)]
    shutil.rmtree(parent, ignore_errors=True)
    return "\n".join([f"== {model}: {info['model_id']} v{info['claude_code_version']} exit {code} "
                      f"{wall}s ${info['api_equivalent_usd']}", f"parent {parent}",
                      *outputs, "FINAL: " + info["final_text"], "STDERR: " + stderr[:300],
                      f"tools: {info['tools_offered']}" if model == "sonnet" else ""])


if __name__ == "__main__":
    ensure_claude()
    with ThreadPoolExecutor(3) as pool:
        print("\n".join(pool.map(smoke, MODELS)))
