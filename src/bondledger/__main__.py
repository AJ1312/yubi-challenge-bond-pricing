import argparse
import json
from pathlib import Path
import sys

from .engine import BookPricer, receipt, verify
from .schema import decode


def read(path):
    return decode(Path(path).read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(prog="bondledger")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("price", "verify"):
        sub.add_parser(name).add_argument("file")
    batch = sub.add_parser("book")
    batch.add_argument("market")
    batch.add_argument("jsonl", help="one bond object per line, or - for stdin")
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    try:
        if args.command == "price":
            print(json.dumps(receipt(read(args.file)), indent=2, ensure_ascii=False))
        elif args.command == "verify":
            print("Replay matched", verify(read(args.file)))
        elif args.command == "book":
            pricer = BookPricer(read(args.market))
            stream = (
                sys.stdin if args.jsonl == "-" else open(args.jsonl, encoding="utf-8")
            )
            failed = False
            with stream:
                for line_no, line in enumerate(stream, 1):
                    try:
                        bond = decode(line)
                        result = pricer.quote(bond)
                        row = {"line": line_no, "id": bond["id"], **result}
                    except (ValueError, ArithmeticError) as exc:
                        failed = True
                        row = {"line": line_no, "error": str(exc)}
                    print(json.dumps(row))
            return int(failed)
        else:
            from .server import serve

            serve(args.host, args.port)
    except (OSError, ValueError, ArithmeticError, RecursionError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
