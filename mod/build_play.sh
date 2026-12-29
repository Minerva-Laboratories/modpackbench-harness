#!/bin/sh
# Compile only the campaign code (modbench.play) of a lane, to load it into a running server.
#
#   build_play.sh LANE        prints the class folder; pass it to /admin {"verb":"campaign_reload","classes":...}
#
# It never touches the jar, which a running server has open. The base classes must be those of the running jar.
set -e
cd "$(dirname "$0")/.."
PACK="$(python3 -I harness/pack.py "$1")"
MAIN="$(echo "$PACK" | sed -n 1p)"; FORGE="$(echo "$PACK" | sed -n 2p)"; NAME="$(echo "$PACK" | sed -n 3p)"
OUT="lanes/$1/build-play/$(date +%s)"
python3 -I harness/merge_sources.py "$MAIN" "$FORGE" "mod/out/client/$NAME/hand" "$OUT" "lanes/$1/overlay"
/usr/lib/jvm/java-21-openjdk-amd64/bin/java -m jdk.compiler/com.sun.tools.javac.Main \
  -nowarn -proc:none -source 8 -target 8 -Xmaxerrs 200 \
  -bootclasspath /usr/lib/jvm/java-8-openjdk-amd64/jre/lib/rt.jar \
  -d "$OUT/classes" "@$OUT/classpath.txt" "@$OUT/sources.txt" 2>&1
echo "$PWD/$OUT/classes"
