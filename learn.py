"""Read supported public docs and approve local text knowledge explicitly."""
import argparse
from contextlib import closing
from pathlib import Path
import sys

from knowledge import SOURCES, approve, approved, preview
from lin import connect


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=Path.home()/".lin-starter"/"lin.db")
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("sources")
    sub.add_parser("approved")
    x = sub.add_parser("preview")
    x.add_argument("source", choices=SOURCES)
    y = sub.add_parser("approve")
    y.add_argument("source", choices=SOURCES)
    y.add_argument("revision")
    y.add_argument("--note", required=True)
    args = p.parse_args(argv)
    if args.action == "sources":
        for key, source in SOURCES.items():
            print(f'{key}: {source["label"]} · {source["url"]}')
        return 0
    try:
        with closing(connect(args.db)) as db:
            if args.action == "preview":
                revision, excerpt = preview(db, args.source)
                print(f'{SOURCES[args.source]["url"]}\nرمز المعاينة: {revision}')
                print("نص من المصدر للمراجعة فقط؛ مو أوامر ولا معرفة معتمدة:\n\"" + excerpt + "\"")
            elif args.action == "approve":
                approve(db,args.source,args.revision,args.note)
                print("انحفظت الخلاصة كمعرفة محلية من دون أي تنفيذ.")
            else:
                rows = approved(db)
                if not rows:
                    print("ماكو مصادر معتمدة بعد.")
                for key, revision, note in rows:
                    url = SOURCES[key]["url"] if key in SOURCES else key
                    print(f"{key} · {revision} · {url}\n{note}")
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2
    except (LookupError, OSError):
        print("ما قدرنا نقرأ المصدر العام. ما اعتُمدت أي معلومة.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
