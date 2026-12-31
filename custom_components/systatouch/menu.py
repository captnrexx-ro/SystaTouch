"""Per-entry display history. Never store received text or live readings."""

from .display import BRANCHES, MENU, TITLES
from .explore import ROWS, commands

GROUPS = [[[i, TITLES[i]] for i in branch] for branch in BRANCHES]
MAX_UNKNOWN = 12


def extra_nodes(explored):
    """Describe archived menu entries without granting navigation."""
    nodes = {}
    for entry in explored:
        path = tuple(entry["path"])
        page = entry["structure"]
        if path and (path[0] not in ROWS or path[-1] not in ("System", "Untermenü")):
            continue
        labels = {(x, y): name for x, y, name in page.get("names", [])}
        buttons = {key: tuple(rect) for key, *rect in page.get("buttons", [])}
        available = {cmd[0] for cmd in commands(path, labels, buttons).values()}
        for (x, y), name in labels.items():
            if not path and y in (107, 208):
                name = (name + labels.get((x, y + 14), "")).replace("-", "")
                if name in MENU.values():
                    continue
                parent = ""
            elif path and x == 46 and y in (53, 87, 121, 155, 189):
                parent = path[0]
                if parent == "Kessel" and name == "Zähler":
                    continue
            else:
                continue
            nodes[(parent, name)] = name in available
    return [
        {"parent": parent, "name": name, "locked": not allowed}
        for (parent, name), allowed in nodes.items()
    ]


class Menu:
    def __init__(self, data=None):
        data = data or {}
        self.discovered = list(data.get("discovered", []))[:MAX_UNKNOWN]
        self.explored = list(data.get("explored", []))[-48:]
        self.dirty = False

    def snapshot(self):
        return {
            "explored": list(self.explored),
            "discovered": list(self.discovered),
        }

    def observe(self, event):
        if event["state"] == "explore" and event.get("record"):
            item = {"path": event["path"], "structure": event["diagnostic"]}
            if item not in self.explored:
                self.explored = self.explored[-47:] + [item]
                self.dirty = True
        if event["state"] == "unknown" and event.get("stable"):
            diag = event["diagnostic"]
            record = {
                "target": event["target"],
                "step": event["step"],
                "fields": sorted(diag["fields"]),
                "buttons": sorted(diag["buttons"]),
            }
            if record not in self.discovered:
                self.discovered = self.discovered[-(MAX_UNKNOWN - 1) :] + [record]
                self.dirty = True
        return {
            **self.snapshot(),
            "groups": GROUPS,
            "extras": extra_nodes(self.explored),
        }
