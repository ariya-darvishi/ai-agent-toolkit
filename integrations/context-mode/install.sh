set -eu
node -e 'const [major,minor]=process.versions.node.split(".").map(Number); if(major<24||(major===24&&minor<15)) process.exit(1)'
npm install --global context-mode@2.2.22 --no-fund --no-audit
node -p "process.execPath"
printf '%s\n' "$(npm root -g)/context-mode/cli.mjs"
test -f "$(npm root -g)/context-mode/cli.mjs"
