class BuildPlanner:
    def plan(self):
        return ["scan", "summarize", "retrieve"]


def normalize_task(task):
    return task.lower().strip()
