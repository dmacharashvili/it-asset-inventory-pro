# Collect every UI text that is translated through t()/helpers, print those missing in the Georgian dictionary.
# Usage (from the project root):  python3 tools/i18n_check.py      needs Node.js
import re, glob, json, os, pathlib, subprocess, sys
root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "frontend")
files = glob.glob(root + "/js/**/*.js", recursive=True)
files = [f for f in files if "i18n" not in f]
S = r'"((?:[^"\\]|\\.)*)"'
pats = [
  r'\bt\(\s*' + S, r'\bui\(\s*' + S, r'\b(?:label|title|hint|intro|empty):\s*' + S,
  r'\b(?:formModal|modal|toast|confirm|confirmBox|pill)\(\s*' + S,
  r'\?\s*' + S + r'\s*:\s*' + S,          # cond ? "a" : "b" (checked below)
  r'\}, \{[^}]*\}, ' + S + r'[,)]',        # formModal submitText
  r'\}, \{\}, ' + S + r'[,)]',
  r'\], [\w.]+(?:\s*\|\|\s*\[\])?, ' + S + r'\)',   # table(..., rows, "empty")
  r'\], (?:[\w.]+ \? )?' + S + r'(?: : ' + S + r')?\)',
  r'\["([a-z_]+)", "([a-z_]+)"(?:, "([a-z_]+)")*\]',
]
keys = set()
for f in files:
    s = open(f, encoding="utf-8").read()
    for p in pats:
        for m in re.finditer(p, s):
            for g in m.groups():
                if g: keys.add(g.encode().decode("unicode_escape").encode("latin1").decode("utf-8") if "\\u" in g else g)
    # whole option/status arrays
    for m in re.finditer(r'\[((?:\s*"[a-z_]+",?)+)\]', s):
        for g in re.findall(r'"([a-z_]+)"', m.group(1)): keys.add(g)
for html in ("index.html", "app.html"):
    s = open(f"{root}/{html}", encoding="utf-8").read()
    for m in re.finditer(r'data-i18n(?:-ph|-aria|-title)?="([^"]+)"', s):
        keys.add(m.group(1).replace("&amp;", "&"))
keys = {k for k in keys if re.search(r"[A-Za-z]", k) and not k.startswith(("/", "#", "app:", "http")) and k not in ("", )}
out = subprocess.run(["node", "-e", f"import('{pathlib.Path(root, 'js', 'i18n.ka.js').as_uri()}').then(m=>console.log(JSON.stringify(Object.keys(m.KA))))"], capture_output=True, text=True)
have = set(json.loads(out.stdout)) if out.returncode == 0 else set()
CODE_WORDS = {"bad","checked","click","dark","en","full","good","gray","green","ka","keydown","light","mousemove","password",
              "purple","required","scroll","selected","text","touchstart","unread","warn","wide"}
missing = sorted(k for k in keys if k not in have and k not in CODE_WORDS)
print(len(keys), "texts checked;", len(missing), "without Georgian translation")
for k in missing: print("  -", k)
sys.exit(1 if missing else 0)
