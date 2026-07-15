import json

with open("/tmp/diff.txt") as f:
    diff = f.read()

prompt = "\n".join([
    "You are a security expert scanning a React 18/TypeScript/Vite micro-frontend application (flyview-cloud-app) for malicious code patterns.",
    "The app uses Module Federation, TanStack Query, i18next, Zustand, Axios, and private @blazeupai npm packages.",
    "Analyze this diff for:",
    "- Hardcoded secrets or tokens (API keys, passwords, private keys, tokens in source code)",
    "- Data exfiltration (fetch/axios/XHR sending env vars or user data to unexpected external hosts)",
    "- Obfuscated code (eval() with dynamic strings, Function() constructor abuse, atob() chains, minified/encoded payloads)",
    "- Backdoors (hidden fetch calls, disguised network requests, postMessage to unknown origins)",
    "- Supply chain attacks (modified package.json, typosquatting packages, unexpected new dependencies, modified lock files)",
    "- XSS vectors (dangerouslySetInnerHTML with unsanitized content, document.write, innerHTML assignments)",
    "- Prototype pollution (Object.assign with user input, __proto__ manipulation)",
    "- Client-side path traversal or SSRF via URL construction",
    "- Unexpected env variable reads (import.meta.env.* used in suspicious ways)",
    "",
    "Return a markdown security report with:",
    "1. A findings table: Severity | Location | Category | Description",
    "2. Overall verdict: SAFE, SUSPICIOUS, or MALICIOUS",
    "",
    "Diff to analyze:",
    diff,
])

payload = {
    "anthropic_version": "vertex-2023-10-16",
    "max_tokens": 1500,
    "messages": [{"role": "user", "content": prompt}]
}
with open("/tmp/payload.json", "w") as f:
    json.dump(payload, f)
print(f"Payload written, prompt length: {len(prompt)}")
