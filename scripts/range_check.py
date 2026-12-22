"""Print, for generated song lengths, what the screen shows and what the app sends, before the export check.
Runs the real fmt/parse/setT/getT functions from the page in node."""
import json, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from choir_practice.audio import SR, ChoirError
from choir_practice.export import _validate

L = [59.4, 59.6, 60.0, 149.0, 149.4, 149.5, 149.6, 149.9, 150.0, 3599.6]
html = (Path(__file__).resolve().parents[1] / "choir_practice/static/index.html").read_text()
js = "const els={};const $=s=>(els[s]=els[s]||{value:''});\n" + html[html.index("function fmt"):html.index("let upAbort")] + \
     "console.log(JSON.stringify(%s.map(x=>{setT('to',x);return [x,$('#to').value,getT('to')]})))" % json.dumps(L)
for x, shown, sent in json.loads(subprocess.check_output(["node", "-e", js])):
    total = round(x * SR) / SR
    try:
        end = _validate(total, 0, sent, 0, 1); r = "ok, end %.5f (song %.5f)" % (end, total)
    except ChoirError as e:
        r = "REJECTED: " + str(e)
    print(f"{x:8} shown {shown:>6} sends {sent:9.4f} -> {r}")
