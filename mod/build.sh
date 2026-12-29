#!/bin/sh
# Build the ModBench jar with the compiler module of the installed Java 21, targeting Java 8.
#
#   build.sh          build mod/src into the main server folder
#   build.sh LANE     build mod/src with the files of lanes/LANE/overlay/ on top, into that lane
#
# Needs the classes that harness/dump_classes.py exports (CLASSLOADER_TEMP in the main server folder).
set -e
cd "$(dirname "$0")/.."
PACK="$(python3 -I harness/pack.py $1)"
MAIN="$(echo "$PACK" | sed -n 1p)"; FORGE="$(echo "$PACK" | sed -n 2p)"; NAME="$(echo "$PACK" | sed -n 3p)"; CLIENT="$(echo "$PACK" | sed -n 4p)"
if [ -n "$1" ]; then
  TARGET="lanes/$1"; OUT="lanes/$1/build"; OVERLAY="lanes/$1/overlay"
else
  TARGET="$MAIN"; OUT="mod/out"; OVERLAY=""
fi
sh mod/build_client.sh "$MAIN" "$FORGE" "$NAME" $CLIENT
python3 -I harness/merge_sources.py "$MAIN" "$FORGE" "mod/out/client/$NAME/hand" "$OUT" $OVERLAY
/usr/lib/jvm/java-21-openjdk-amd64/bin/java -m jdk.compiler/com.sun.tools.javac.Main \
  -nowarn -proc:none -source 8 -target 8 \
  -bootclasspath /usr/lib/jvm/java-8-openjdk-amd64/jre/lib/rt.jar \
  -d "$OUT/classes" "@$OUT/classpath.txt" "@$OUT/sources.txt"
python3 -I harness/pack_jar.py "$OUT" "$TARGET/mods/modbench-0.1.jar" ${CLIENT:+"mod/out/client/$NAME"}
