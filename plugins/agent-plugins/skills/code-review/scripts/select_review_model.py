"""Resolve the controlling session's review preference to a model and effort."""

import argparse
import json


# Ordered choices let the controller restrict the selection to its host catalog.
ROUTES = {
    "economy": ("medium", ("gpt-6.1-terra", "gpt-6-luna", "gpt-6.1-sol",
                           "gpt-6-sol", "gpt-6-astra", "gpt-6.2-astra", "gpt-6.2-sol")),
    "balanced": ("medium", ("gpt-6.1-sol", "gpt-6.2-sol", "gpt-6-astra",
                            "gpt-6.2-astra", "gpt-6-sol", "gpt-6.1-terra", "gpt-6-luna")),
    "thorough": ("high", ("gpt-6-astra", "gpt-6.2-astra", "gpt-6.2-sol",
                          "gpt-6.1-sol", "gpt-6-sol", "gpt-6.1-terra", "gpt-6-luna")),
}


def select(level, available, model=None, effort=None):
    default_effort, candidates = ROUTES[level]
    choices = (model,) if model else candidates
    for candidate in choices:
        if candidate in available:
            return {"level": level, "model": candidate, "effort": effort or default_effort}
    raise ValueError(f"No available model matches {', '.join(choices)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--level", required=True, choices=ROUTES)
    parser.add_argument("--available", nargs="+", required=True, help="Model IDs offered by the review host")
    parser.add_argument("--model", help="Exact model requested by the user")
    parser.add_argument("--effort", help="Explicit effort supported by the selected model")
    args = parser.parse_args()
    try:
        route = select(args.level, args.available, args.model, args.effort)
    except ValueError as exc:
        parser.exit(2, f"{exc}\n")
    print(json.dumps(route))


if __name__ == "__main__":
    main()
