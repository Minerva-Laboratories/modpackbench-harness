"""stop_lane.py LANE WORLD: ask a server started with serve_lane.py to save and stop."""
import sys

from server import Server

print(Server.attach(sys.argv[2], lane=sys.argv[1]).admin("stop"))
