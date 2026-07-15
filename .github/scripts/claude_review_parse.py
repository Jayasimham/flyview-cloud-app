import json, os

raw = open("/tmp/vertex_response.json").read() if os.path.exists("/tmp/vertex_response.json") else "{}"
http_status = os.environ.get("HTTP_STATUS", "000")
score = 0; findings = []; summary = f"Claude review unavailable (HTTP {http_status})"

if http_status != "200":
    try:
        err = json.loads(raw).get("error", {})
        print(f"GCP error [{http_status}]: {err.get('status','?')} — {err.get('message','(no message)')[:400]}")
    except Exception:
        print(f"GCP raw response [{http_status}]: {raw[:400]}")


def extract_json(text):
    """Extract the outermost JSON object from text using balanced-brace scanning."""
    depth = 0
    start = None
    for i, ch in enumerate(text):
        if ch == '{':
            if depth == 0:
                start = i
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0 and start is not None:
                return text[start:i+1]
    return None


try:
    r = json.loads(raw)
    text = r.get("content", [{}])[0].get("text", "")
    print("Claude text preview:", text[:300])
    m_str = extract_json(text)
    if m_str:
        try:
            review = json.loads(m_str)
        except json.JSONDecodeError as e:
            print(f"Claude parse error (full JSON): {e} — attempting partial recovery")
            import re
            score_m = re.search(r'"score"\s*:\s*(\d+)', m_str)
            summary_m = re.search(r'"summary"\s*:\s*"([^"]*)"', m_str)
            findings_m = re.findall(
                r'\{[^{}]*"severity"\s*:\s*"[^"]*"[^{}]*"location"\s*:\s*"[^"]*"[^{}]*"message"\s*:\s*"[^"]*"[^{}]*\}',
                m_str
            )
            if score_m:
                score    = min(100, max(0, int(score_m.group(1))))
                summary  = summary_m.group(1) if summary_m else f"Partial response (truncated at {len(m_str)} chars)"
                findings = [json.loads(f) for f in findings_m if f]
                print(f"Partial recovery: score={score}, findings={len(findings)}")
            review = None
        else:
            score    = min(100, max(0, int(review.get("score", 0))))
            findings = review.get("findings", [])
            summary  = review.get("summary", "")
except Exception as e:
    print(f"Claude parse error: {e}")

with open("claude.json", "w") as f:
    json.dump({"score": score, "findings": findings, "summary": summary}, f)

with open(os.environ["GITHUB_OUTPUT"], "a") as f:
    f.write(f"score={score}\n")
print(f"Claude review score: {score} | Findings: {len(findings)} | Summary: {summary}")
