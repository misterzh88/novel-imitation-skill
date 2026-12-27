# -*- coding: utf-8 -*-
"""导出 73 条钩子句审阅清单，一本一表，带留空批注列。

只读，不改任何产物。给的是人工过目用的表，判据结论一栏直接调用
check_titles 的 check_one，与正式门禁同一份代码，不另写一套判断。

用法: python title_review.py <抓取根目录> [--out 清单.md] | --selftest
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_titles import check_one, clen, hook_of, load_names, load_work


def collect(root):
    books = []
    for d in sorted(os.listdir(root)):
        bd = os.path.join(root, d)
        tj = os.path.join(bd, '发布分篇', '_标题.json')
        if not os.path.isfile(tj):
            continue
        data = json.load(open(tj, encoding='utf-8'))
        books.append({'dir': bd, 'name': d,
                      'work': load_work(bd) or data.get('work', ''),
                      'names': load_names(bd),
                      'parts': data.get('parts', [])})
    return books


def render(books):
    out = ['# 钩子句审阅清单', '']
    n = sum(len(b['parts']) for b in books)
    out += ['共 %d 本书，%d 条钩子句。' % (len(books), n),
            '',
            '判定列由 `check_titles.py` 的判据函数生成，与正式门禁同源，只判格式不问好坏。'
            '「看法」列留给人工，填「留」「改」或直接写新句。',
            '']
    for b in books:
        out += ['## %s' % b['work'], '',
                '原名 %s ｜ %d 篇 ｜ 主角 %s' % (b['name'], len(b['parts']),
                                             '-'.join(b['names']) or '(名单空)'), '',
                '| 篇 | 字 | 钩子句 | 判定 | 看法 |', '|---|---|---|---|---|']
        for p in b['parts']:
            mp = p.get('mp', '')
            t = hook_of(mp, b['work'])
            lv, why = check_one(mp, b['work'], '', b['names'])
            st = 'FAIL' if 'FAIL' in lv else ('WARN' if 'WARN' in lv else 'PASS')
            out.append('| %02d | %d | %s | %s | |'
                       % (p.get('no'), clen(t), t.replace('|', '｜'), st))
        out.append('')
    return '\n'.join(out)


def main():
    if "--selftest" in sys.argv:
        # 纯导出工具，无判据可测。自检只验一件事：判据列与 check_titles 同源可调。
        book = '真千金'
        mp = book + '｜穿成真千金那天，我进门就把全家训了一遍'
        lv, _ = check_one(mp, book, '', [])
        assert 'FAIL' not in lv, lv
        lv, _ = check_one('', book, '', [])
        assert 'FAIL' in lv, lv
        assert hook_of(mp, book) == '穿成真千金那天，我进门就把全家训了一遍'
        print('SELFTEST PASS')
        return 0
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    books = collect(sys.argv[1])
    if not books:
        print('未找到任何 发布分篇/_标题.json')
        return 1
    md = render(books)
    if '--out' in sys.argv:
        p = sys.argv[sys.argv.index('--out') + 1]
        open(p, 'w', encoding='utf-8').write(md + '\n')
        print('已写入 %s' % p)
    else:
        print(md)
    return 0


if __name__ == '__main__':
    sys.exit(main())
