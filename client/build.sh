#!/bin/sh
# Build the helper mod for the replay client and put it into the mods folder of the instance.
#
#   build.sh           the real one, compiled against the classes that the first start of the client exported
#   build.sh stage1    the small one for that first start, compiled against the server's classes
#
# client/stubs has the outlines of two classes of the game that this start did not export. They do not get into the jar.
#
# The compiler is the module of the installed Java 21, as in mod/build.sh. An open client keeps the old one.
set -e
cd "$(dirname "$0")/.."
python3 -I client/sources.py $1
/usr/lib/jvm/java-21-openjdk-amd64/bin/java -m jdk.compiler/com.sun.tools.javac.Main \
  -nowarn -proc:none -source 8 -target 8 \
  -bootclasspath /usr/lib/jvm/java-8-openjdk-amd64/jre/lib/rt.jar \
  -sourcepath client/stubs -implicit:none \
  -d client/build/classes @client/build/classpath.txt @client/build/sources.txt
python3 -I client/pack.py
