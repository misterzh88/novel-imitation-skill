# -*- coding: utf-8 -*-
"""去AI味扫描器。用法: python deai_scan.py <正文> [--json out] | --selftest
退出码: 有 FAIL 返 1, 仅 WARN 返 0。"""
import json, re, sys, statistics

AI_JOINERS = ('这一刻','突然意识到','终于明白','某种说不清','无法言喻','五味杂陈',
              '空气凝固','时间静止','世界安静下来','心底最柔软','一股暖流','心防',
              '心墙','破碎感','宿命感','少年感','眼底闪过','眼眸','仿佛','好像')
SIMILE = ('仿佛','好像','宛如','如同','像')
# 非重叠匹配，长词优先，避免「好像」被「像」再计一次
SIMILE_RE = re.compile('|'.join(SIMILE))
QUOTES = '「」『』“”"'
# D5 两档：句首总结语（后接标点）或句末收束词。普通副词用法（他终究还是到了）不计。
TAIL_HEADS = ('说到底','归根结底','原来如此','这一切','所有的一切')
TAIL_ENDS = ('原来如此','归根结底','说到底','注定','命运','宿命','这一切','所有的一切')

def _sents(text):
    text = re.sub(r'\s+','', text or '')
    return [s for s in re.split(r'(?<=[。！？])', text) if s]

def _core(s):
    """去掉句首引号与标点，供同构比对"""
    return re.sub(r'^[^\u4e00-\u9fffA-Za-z0-9]+', '', s or '')

def scan(text):
    sents = _sents(text)
    n = max(len(sents),1)
    fails, warns = [], []
    joined = ''.join(sents)
    jh = sum(joined.count(w) for w in AI_JOINERS)
    if jh/n*100 >= 8:
        fails.append('D1 AI衔接词%d处 每百句%.0f 阈值8' % (jh, jh/n*100))
    elif jh/n*100 >= 3:
        warns.append('D1 AI衔接词%d处' % jh)
    sh = len(SIMILE_RE.findall(joined))
    if sh/n*100 >= 6:
        fails.append('D2 比喻词%d处 每百句%.0f 阈值6' % (sh, sh/n*100))
    elif sh/n*100 >= 2:
        warns.append('D2 比喻词%d处' % sh)
    # D3 只比正文同构，跳过含引号的对白（连续对白各句都以引号开头，非排比）
    trip = 0
    for i in range(len(sents)-2):
        a,b,c = sents[i], sents[i+1], sents[i+2]
        if any(q in a+b+c for q in QUOTES):
            continue
        ca,cb,cc = _core(a), _core(b), _core(c)
        if len(ca)>2 and len(cb)>2 and len(cc)>2 and ca[:2]==cb[:2]==cc[:2]:
            trip += 1
    if trip >= 3:
        fails.append('D3 三连排比同构句%d处 阈值3' % trip)
    if len(sents) >= 5:
        sd = statistics.pstdev([len(s) for s in sents])
        if sd < 6:
            warns.append('D4 句长标准差%.1f 偏均一(<6)' % sd)
    # D5 只判「段尾总结语」：末句以总结词起句并带标点，或句末落在收束词上。
    # 普通副词用法（他终究还是到了 / 从此不许进门）与对白内引用不计入。
    paras = [p for p in re.split(r'\n+', text or '') if p.strip()]
    tail = 0
    for p in paras:
        ps = _sents(p)
        if not ps or any(q in ps[-1] for q in QUOTES):
            continue
        s = ps[-1].strip()
        s0 = s.rstrip('。！？…')
        hit = any(s.startswith(w) and len(s) > len(w) and s[len(w)] in '，,：:、'
                  for w in TAIL_HEADS)
        if not hit and s0 and any(s0.endswith(w) for w in TAIL_ENDS):
            hit = True
        if hit:
            tail += 1
    if tail >= 3:
        fails.append('D5 段尾总结句%d段 阈值3' % tail)
    return fails, warns

def main():
    if '--selftest' in sys.argv:
        good = ('他推开门，屋里空荡荡的。桌上摆着半碗凉饭。她忽然开口：“钱我拿走了。”\n'
                '他愣住了，追出去两步。巷口的灯坏了一盏，影子歪在墙上。\n')
        f,_ = scan(good)
        assert not f, f
        bad = '这一刻，他突然意识到一切都变了，仿佛整个世界都安静下来。这注定是命运的归宿，说到底，原来如此。'
        f2,_ = scan(bad*3)
        assert f2, '故障注入未报错'
        # 句中「说到底」「终究」不得误判为段尾总结（存量书实测误伤形态）
        mid = ('说到底是我发虚，躲在这儿翻闲书叫管事姑姑撞上。\n'
               '当今皇上终究也是帝王，勤政上头还算说得过去。\n' * 3)
        f3,_ = scan(mid)
        assert not any(x.startswith('D5') for x in f3), f3
        # 普通副词收束与单句成段不算段尾总结（不做笼中雀实测形态）
        plain = ('他终究还是到了。\n韩府从此不许他再随意进门。\n'
                 '父亲虽有疑虑，终究点头了。\n')
        f4,_ = scan(plain)
        assert not any(x.startswith('D5') for x in f4), f4
        # 连续对白不得判为三连排比（三本实测误伤形态）
        dlg = '「浪琴。」「这表多少钱？」「一万二。」'
        f5,_ = scan(dlg)
        assert not any(x.startswith('D3') for x in f5), f5
        # 非重叠计数：「好像」不得被「像」重复计
        assert len(SIMILE_RE.findall('他好像来了。')) == 1
        print('SELFTEST PASS'); return 0
    if len(sys.argv) < 2:
        print('用法: python deai_scan.py <正文> [--json out] | --selftest'); return 2
    text = open(sys.argv[1], encoding='utf-8').read()
    fails, warns = scan(text)
    if '--json' in sys.argv and sys.argv.index('--json') + 1 < len(sys.argv):
        rep = {'file': sys.argv[1], 'fails': fails, 'warns': warns, 'exit': 1 if fails else 0}
        json.dump(rep, open(sys.argv[sys.argv.index('--json')+1],'w',encoding='utf-8'), ensure_ascii=False, indent=1)
    for x in fails: print('FAIL', x)
    for x in warns: print('WARN', x)
    print('DEAI %s' % ('FAIL' if fails else 'PASS'))
    return 1 if fails else 0

if __name__ == '__main__':
    sys.exit(main())
