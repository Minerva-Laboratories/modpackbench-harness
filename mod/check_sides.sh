#!/bin/sh
# check_sides.sh LANE [quick]: two checks of a build without the game. Run it after mod/build.sh LANE.
# 1. What our classes use must be there on a server. The compiler also sees what only the client has.
# 2. For a pack with "client" in pack.json, every class of the mods must still link with core/ClientTransformer.java and the stand-ins of
#    mod/fake. This takes about two minutes; "quick" leaves it out.
set -e
cd "$(dirname "$0")/.."
PACK="$(python3 -I harness/pack.py "$1")"
MAIN="$(echo "$PACK" | sed -n 1p)"; FORGE="$(echo "$PACK" | sed -n 2p)"; NAME="$(echo "$PACK" | sed -n 3p)"; CLIENT="$(echo "$PACK" | sed -n 4p)"
OUT="$(mktemp -d)"
FAKE="mod/out/client/$NAME"
LIBS="$(find "$MAIN/libraries" -name '*.jar' | tr '\n' ':')"
MODS="$(find "$MAIN/mods" -name '*.jar' ! -name 'modbench*' | sort | tr '\n' ':')"
OWN="lanes/$1/build/classes:$FAKE/made:$FAKE/hand:$(find "$MAIN/libraries" -name 'asm-debug-all*.jar' | head -1):$(find "$MAIN/libraries" -name 'launchwrapper*.jar' | head -1)"
/usr/lib/jvm/java-21-openjdk-amd64/bin/java -m jdk.compiler/com.sun.tools.javac.Main -nowarn -proc:none -source 8 -target 8 \
  -bootclasspath /usr/lib/jvm/java-8-openjdk-amd64/jre/lib/rt.jar -cp "$OWN" -d "$OUT" mod/check/modbench/core/*.java
SERVER="$MAIN/CLASSLOADER_TEMP/:$MAIN/$FORGE:$MAIN/minecraft_server.1.12.2.jar:$LIBS"
[ -z "$CLIENT" ] || WHOLE="$FAKE/made/fakeclient/:$FAKE/game/:"
JAVA="/usr/lib/jvm/java-8-openjdk-amd64/bin/java -Xmx4g -cp $OUT:$OWN"
$JAVA modbench.core.Sides "lanes/$1/build/classes" "$WHOLE$FAKE/hand/:$SERVER" "${MODS%:}" $CLIENT
[ "$2" = quick ] || [ -z "$CLIENT" ] || $JAVA modbench.core.Link "$SERVER" "${MODS%:}" "$FAKE/game"
