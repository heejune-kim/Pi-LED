"""클립 조회·정리. 지운 클립은 content/trash 로 옮기므로 되살릴 수 있다(docs/CONTENT.md).

  python3 tools/media/manage_clips.py stats
  python3 tools/media/manage_clips.py list --older-than 30
  python3 tools/media/manage_clips.py remove --older-than 60 --source generated          # 미리보기
  python3 tools/media/manage_clips.py remove --older-than 60 --source generated --yes    # 실행
  python3 tools/media/manage_clips.py remove --oldest 100 --yes
  python3 tools/media/manage_clips.py keep user-cat        # 정리에서 제외(--off 로 해제)
  python3 tools/media/manage_clips.py restore --all
  python3 tools/media/manage_clips.py empty-trash --yes    # 완전 삭제
"""
import argparse
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'media'))
import record  # noqa: E402

SOURCES = ('emoji', 'generated', 'user', 'web')


def clips(base):
    """[(추가일, 이름, 출처, 경로, 보존)] 오래된 순."""
    out = []
    for path in base.rglob('*.anim'):
        info = record.read(path)
        added = info.get('added') or date.fromtimestamp(path.stat().st_mtime).isoformat()
        source = path.parent.name if path.parent != base else 'emoji'
        out.append((added, path.stem, source, path, bool(info.get('keep'))))
    return sorted(out, key=lambda c: c[:2])


def select(items, args, today):
    picked = [c for c in items
              if (not args.source or c[2] == args.source)
              and (not args.name or c[1] in args.name)
              and (args.older_than is None
                   or (today - datetime.strptime(c[0], '%Y-%m-%d').date()).days >= args.older_than)]
    if args.oldest is not None:
        picked = [c for c in picked if not c[4]][:args.oldest]
    return picked


def move(path, source_dir, target_dir):
    target = target_dir / path.relative_to(source_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    side = path.with_suffix('.json')
    if side.is_file():
        side.replace(target.with_suffix('.json'))
    path.replace(target)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('action',
                    choices=['stats', 'list', 'remove', 'keep', 'restore', 'empty-trash'])
    ap.add_argument('name', nargs='*')
    ap.add_argument('--source', choices=SOURCES)
    ap.add_argument('--older-than', type=int, metavar='DAYS')
    ap.add_argument('--oldest', type=int, metavar='N')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--off', action='store_true')
    ap.add_argument('--yes', action='store_true', help='실제로 실행')
    ap.add_argument('--content', default=str(ROOT / 'content'))
    args = ap.parse_args(argv)
    base, trash = Path(args.content, 'clips'), Path(args.content, 'trash')

    if args.action == 'stats':
        items = clips(base)
        print('클립 %d개, %.0fMB' % (len(items), sum(c[3].stat().st_size for c in items) / 1e6))
        for (added, source), n in sorted(Counter((c[0], c[2]) for c in items).items()):
            print('  %s  %-9s %4d' % (added, source, n))
        print('보존 %d개, 휴지통 %d개' % (sum(c[4] for c in items), len(clips(trash))))
    elif args.action == 'list':
        for added, name, source, _, keep in select(clips(base), args, date.today()):
            print('%s  %-9s %s%s' % (added, source, name, '  [보존]' if keep else ''))
    elif args.action == 'keep':
        found = [c for c in clips(base) if c[1] in args.name]
        if not found:
            raise SystemExit('해당하는 이름이 없습니다')
        for c in found:
            record.write(c[3], keep=not args.off)
            print('%s: %s' % (c[1], '보존 해제' if args.off else '보존'))
    elif args.action == 'remove':
        # 조건 없이 전부 지우는 실수를 막는다.
        if not (args.name or args.source or args.older_than is not None or args.oldest is not None):
            raise SystemExit('이름, --source, --older-than, --oldest 중 하나가 필요합니다')
        picked = [c for c in select(clips(base), args, date.today()) if not c[4]]
        for c in picked:
            if args.yes:
                move(c[3], base, trash)
        for c in picked[:10]:
            print(' ', c[0], c[1])
        print('%d개 %s' % (len(picked), '휴지통으로 옮겼습니다' if args.yes
                          else '대상입니다. 실행하려면 --yes'))
    elif args.action == 'restore':
        if not (args.name or args.all or args.source):
            raise SystemExit('이름, --source, --all 중 하나가 필요합니다')
        picked = select(clips(trash), args, date.today())
        for c in picked:
            move(c[3], trash, base)
        print('%d개 되살렸습니다' % len(picked))
    else:
        items = clips(trash)
        if args.yes:
            for c in items:
                if c[3].with_suffix('.json').is_file():
                    c[3].with_suffix('.json').unlink()
                c[3].unlink()
        print('%d개 %s' % (len(items), '완전히 지웠습니다' if args.yes else '대상입니다. 실행하려면 --yes'))


if __name__ == '__main__':
    main()
