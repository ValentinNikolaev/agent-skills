READY = "ready"
DONE = "done"
STAGES = {READY, DONE}


def accepts(stage):
    return stage in STAGES
