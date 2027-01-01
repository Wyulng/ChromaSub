from __future__ import annotations

import argparse
import sys

from chromasub.app import ChromaSubApp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ChromaSub bilingual visual-novel subtitle overlay")
    parser.add_argument("--demo", action="store_true", help="Start in standalone Demo/Preview mode")
    parser.add_argument("--self-test", action="store_true", help="Open demo overlay briefly and exit")
    args = parser.parse_args(argv)
    app = ChromaSubApp(sys.argv, force_demo=args.demo or args.self_test, self_test=args.self_test)
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
