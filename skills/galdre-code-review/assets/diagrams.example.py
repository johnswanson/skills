"""Example diagrams module for a review workspace (copy it to diagrams.py and replace the diagrams).

Prefer reladraw: write the diagram as reladraw source text, and the build renders it in the page's light and dark
themes. Use a diagrams_lib function only when reladraw cannot say the arrangement.
"""
from diagrams_lib import D, C0, C1, C2

# reladraw: say where each box goes; the tool works out the distances. Red marks the problem, green the fix.
CALL_PATH = """
style bad   border: #d1242f  text: (color: #d1242f)

node api     "POST /api/task"
node check   "check-permissions"  right of api
node db      "database: task"  right of check  style: bad

edge api -> check  "calls"
edge check -> db   "writes before the check ends"  line: (color: #d1242f)
"""

# The fix variant: the same nodes in the same places, so the Problem | Fix switch changes only what the fix changes.
CALL_PATH_FIX = """
style good  border: #1a7f37  text: (color: #1a7f37)

node api     "POST /api/task"
node check   "check-permissions"  right of api
node db      "database: task"  right of check  style: good

edge api -> check  "calls"
edge check -> db   "writes after the check ends"  line: (color: #1a7f37)
"""


def call_path_d():
    # The fallback: explicit coordinates. Labels go under the boxes, because a 60-pixel gap has no room for them.
    return (D("call", 760, 110, "The endpoint writes before the check ends")
            .box("api", C0, 20, "POST /api/task")
            .box("check", C1, 20, "check-permissions")
            .box("db", C2, 20, "database: task", bad=True)
            .edge("api", "r", "check", "l", "calls", lab=(250, 90), anchor="middle")
            .edge("check", "r", "db", "l", "writes before the check ends", bad=True, lab=(510, 90), anchor="middle"))


DIAGRAMS = {
    "2": [(CALL_PATH, "The endpoint writes the task before the permission check ends.",
           {"fix": CALL_PATH_FIX, "fix_caption": "The fix: the write happens after the check."})],
    "3": [(call_path_d, "The same mechanism drawn with explicit coordinates.")],
}
