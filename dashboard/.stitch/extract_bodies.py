from pathlib import Path
import re

base = Path(__file__).resolve().parent
for name in [
    "login",
    "register",
    "shell",
    "live",
    "runs",
    "runDetail",
    "compare",
    "apiKeys",
    "setup",
    "home",
]:
    p = base / f"{name}.html"
    html = p.read_text(encoding="utf-8", errors="replace")
    body = re.search(r"<body[^>]*>([\s\S]*)</body>", html)
    b = body.group(1) if body else ""
    b = re.sub(r'src="data:image/[^\"]+"', 'src=""', b)
    b = re.sub(r"url\(data:image/[^\)]+\)", "url()", b)
    out = base / f"{name}.body.html"
    out.write_text(b, encoding="utf-8")
    print(f"{name}: {out.stat().st_size}")

login = (base / "login.html").read_text(encoding="utf-8", errors="replace")
m = re.search(r"globalThis\.tailwind\.config\s*=\s*(\{[\s\S]*?\n\}\s*);", login)
if m:
    (base / "tailwind.theme.js").write_text(
        "export default " + m.group(1).rstrip().rstrip(";"),
        encoding="utf-8",
    )
    print("theme ok")
