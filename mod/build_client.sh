#!/bin/sh
# build_client.sh SERVER FORGE PACK [client]: make the stand-ins for the client in mod/out/client/PACK. mod/build.sh runs it.
#
#   tool   mod/fake/tool, compiled
#   game   the classes of the game with readable names, and with what Forge would take out on a server. Only to compile against
#   hand   mod/fake/src, compiled. The mod is compiled against them
#   made   with "client": the stand-ins for all that the mods of the pack use, which pack_jar.py puts into the jar. notes.txt tells what to look at
#
# game and made hold code that belongs to the game: they never leave this computer.
set -e
cd "$(dirname "$0")/.."
MAIN="$1"; FORGE="$1/$2"; OUT="mod/out/client/$3"; SERVER="$MAIN/minecraft_server.1.12.2.jar"
LIBS="$FORGE:$(find "$MAIN/libraries" -name '*.jar' | tr '\n' ':')"
JAVAC="/usr/lib/jvm/java-21-openjdk-amd64/bin/java -m jdk.compiler/com.sun.tools.javac.Main -nowarn -proc:none -source 8 -target 8
  -bootclasspath /usr/lib/jvm/java-8-openjdk-amd64/jre/lib/rt.jar"
MAKE="/usr/lib/jvm/java-8-openjdk-amd64/bin/java -Xmx4g -cp $OUT/tool:$LIBS MakeFakes $FORGE $SERVER"

WANTED="$( (cat mod/build_client.sh; find mod/fake -name '*.java' | sort | xargs cat; ls -l "$FORGE"; find "$MAIN/mods" -name '*.jar' ! -name 'modbench*' -printf '%P %s\n' | sort; echo "$4") | sha256sum)"
[ "$(cat "$OUT/stamp" 2>/dev/null)" = "$WANTED" ] && exit 0
rm -rf "mod/out/client/$3/hand" "mod/out/client/$3/made" "mod/out/client/$3/stamp"
mkdir -p "$OUT/tool" "$OUT/hand" "$OUT/made"
$JAVAC -cp "$LIBS" -d "$OUT/tool" mod/fake/tool/MakeFakes.java
[ -e "$OUT/game/net" ] || $MAKE "$OUT/game"
find mod/fake/src -name '*.java' > "$OUT/sources.txt"
$JAVAC -cp "$OUT/game:$LIBS" -d "$OUT/hand" "@$OUT/sources.txt"
[ -z "$4" ] || $MAKE "$MAIN/mods" "$OUT/hand" "$OUT/made"
echo "$WANTED" > "$OUT/stamp"
