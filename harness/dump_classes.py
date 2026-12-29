"""Boot once and keep the classes as Forge loads them (readable class names, SRG members).

Forge writes them to CLASSLOADER_TEMP in the server folder, where mod/build.sh reads them.
They are only a compile-time classpath. They contain game code: never publish them.
"""
import sys

from pack import Pack
from server import Server, copy_world

world = sys.argv[1]
copy_world("world-base", world)
with Server(world, jvm=["-Dlegacy.debugClassLoading=true", "-Dlegacy.debugClassLoadingSave=true"]) as s:
    s.advance(100)
for dump in sorted(Pack().server.glob("CLASSLOADER_TEMP*")):
    print(dump, "classes", sum(1 for _ in dump.rglob("*.class")))
