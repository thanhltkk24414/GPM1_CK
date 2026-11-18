set -e
cd "$(dirname "$0")"
npx esbuild src/main.tsx --bundle --minify --format=iife --jsx=automatic --target=es2020 --define:process.env.NODE_ENV='"production"' --outfile=out.js --log-level=warning
python - <<'PY'
head=open("shell_head.html",encoding="utf-8").read()
js=open("out.js",encoding="utf-8").read().replace("</script","<\/script")
open("dashboard_prototype.html","w",encoding="utf-8").write(head+'<div id="root"></div>\n<script>\n'+js+'\n</script>\n')
PY
