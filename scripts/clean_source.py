# -*- coding: utf-8 -*-
"""原文清洗：抓取头部元信息、章节序号行、全文完尾标一律剔除，再切句。
独立成步，供 fetch 与 split 复用，判据确定、跨模型一致。

用法:
    python clean_source.py <原文.txt> [--out 清洗后.txt] [--report]
    或在代码里: from clean_source import clean_text, clean_lines

规则（全部为确定性字符串判定，无模型参与）:
  1. 头部连续行：标题：/作者：/来源：/抓取日期：/出处：/载于/记录于，以及其前的空行
  2. 章节序号行：整行去空白后仅由 1-3 位阿拉伯数字组成（1 / 01 / 12）
  3. 尾标行：以 ——全文完—— / ——全文终—— / 备案号 / ———— 开头
  4. 正文首句若被头部粘连（抓取时头部与正文同一行），按日期或 URL 之后截断

清洗后句数不保证与原文句数相等，句槽以清洗结果重新生成，一律以本脚本输出为准。
"""
import re
import sys

HEADER_KEYS = ('标题：', '标题:', '作者：', '作者:', '来源：', '来源:',
               '抓取日期：', '抓取日期:', '出处：', '出处:')
TAIL_PREFIX = ('——全文完——', '——全文终——', '备案号', '————', '---',
               '（全文完）', '(全文完)', '（全文终）', '(全文终)', '全文完', '全文终',
               '(已完结)', '（已完结）', '已完结')
# 行内章节序号：句首或引号括号后紧跟 1-3 位数字，再接正文。
# 例：「】05床榻上…」剥掉 】05 后保留 】与正文；「01陈睦洲喂药」剥掉 01。
INLINE_ORD = re.compile(r'^([】\]）)」』"\'”’]?)(\d{1,3})(?=[^\d.,，。！？、；：…—\s])')
# 带点号的行首序号：4.韩磊的父母 / 9.「你尽管试。」
# 排除小数：9.9元 / 3.5万（点号后仍为数字即不匹配）
INLINE_ORD_DOT = re.compile(r'^([】\]）)」』"\'”’]?)(\d{1,3})[.、](?=[^\d\s])')

# 头部与正文粘连时的截断锚点：抓取日期 / 载于日期 / 记录于日期
GLUE_RE = re.compile(
    r'^(?:标题|作者|来源|抓取日期|出处)[：:].*?'
    r'(?:抓取日期[：:]\d{4}-\d{2}-\d{2}'
    r'|(?:载于|记录于)\d{4}年\d{1,2}月(?:\d{1,2}日)?)')
NUM_LINE_RE = re.compile(r'^\d{1,3}[.、]?$')


def clean_lines(lines):
    """返回 (清洗后行列表, 统计)"""
    stat = {'header': 0, 'num': 0, 'tail': 0}
    lines = list(lines)
    carry = ''
    while lines:
        s = lines[0].strip()
        if not s:
            lines.pop(0)
            continue
        if any(s.startswith(k) for k in HEADER_KEYS):
            stat['header'] += 1
            lines.pop(0)
            m = GLUE_RE.match(s)
            if m and s[m.end():].strip():
                carry = s[m.end():].lstrip()
                break
            continue
        break
    out = []
    if carry:
        out.append(carry)
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if NUM_LINE_RE.match(s):
            stat['num'] += 1
            continue
        if s.startswith(TAIL_PREFIX):
            stat['tail'] += 1
            continue
        m = INLINE_ORD_DOT.match(s)
        if m and int(m.group(2)) <= 99:
            s = m.group(1) + s[m.end():]
            stat['num'] += 1
        else:
            m = INLINE_ORD.match(s)
            if m and int(m.group(2)) <= 99:
                s = m.group(1) + s[m.end():]
                stat['num'] += 1
        out.append(s)
    return out, stat


def clean_text(text):
    """整篇清洗，返回 (清洗文本, 统计)"""
    return_line, stat = clean_lines(text.split('\n'))
    if return_line:
        m = GLUE_RE.match(return_line[0])
        if m:
            rest = return_line[0][m.end():].lstrip()
            if rest:
                return_line[0] = rest
                stat['header'] += 1
            else:
                return_line.pop(0)
    return '\n'.join(return_line), stat


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args or '--selftest' in sys.argv:
        if '--selftest' in sys.argv:
            t = ('标题：测试书名\n作者：某人\n来源：https://x/y/\n抓取日期：2026-01-01\n\n'
                 '正文第一句。\n1\n正文第二句。\n02\n正文第三句。\n——全文完——\n备案号:ABC\n')
            c, s = clean_text(t)
            assert c == '正文第一句。\n正文第二句。\n正文第三句。', repr(c)
            assert s['num'] == 2 and s['tail'] == 2, s
            glued = '标题：书作者：人来源：https://x抓取日期：2026-01-01正文起头。次句。'
            c2, s2 = clean_text(glued)
            assert c2 == '正文起头。次句。', repr(c2)
            keep = '三日后他回来了。二人在门口站了许久。'
            c3, _ = clean_text(keep)
            assert c3 == keep, repr(c3)
            # 行内序号：】05床榻上 / 01陈睦洲喂药
            inline = '】05床榻上，我缩在他胸前。\n01陈睦洲喂药的手顿了顿。\n9.9 元的套餐。'
            c4, s4 = clean_text(inline)
            assert c4 == '】床榻上，我缩在他胸前。\n陈睦洲喂药的手顿了顿。\n9.9 元的套餐。', repr(c4)
            assert s4['num'] == 2, s4
            # 已完结尾标
            tail2 = '正文末句。\n(已完结):YXXBJ40JLXrBPPukEqG9Yhvp8'
            c5, s5 = clean_text(tail2)
            assert c5 == '正文末句。', repr(c5)
            assert s5['tail'] == 1, s5
            # 带点号行首序号：小数不得误伤
            dot = '4.韩磊的父母并不疼他。\n9.「你尽管试。」\n9.9半小时的会员团了一年。\n3.5万块钱。'
            c6, s6 = clean_text(dot)
            assert c6 == '韩磊的父母并不疼他。\n「你尽管试。」\n9.9半小时的会员团了一年。\n3.5万块钱。', repr(c6)
            assert s6['num'] == 2, s6
            print('SELFTEST PASS')
            return 0
        print('用法: python clean_source.py <原文.txt> [--report] | --selftest')
        return 2
    path = args[0]
    text = open(path, encoding='utf-8').read()
    cleaned, stat = clean_text(text)
    print('清洗完成：删头部%d行 删序号行%d 删尾标%d' % (stat['header'], stat['num'], stat['tail']))
    print('正文首句：%s' % cleaned[:60])
    if '--out' in sys.argv:
        out = sys.argv[sys.argv.index('--out') + 1]
        with open(out, 'w', encoding='utf-8') as f:
            f.write(cleaned + '\n')
        print('已写入 %s' % out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
