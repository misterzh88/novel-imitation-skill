# -*- coding: utf-8 -*-
"""钩子句校验：公众号发布标题的确定性门禁，无模型参与。

本脚本判的是**每篇一条的钩子句**（16-20 字），不是全书作品名（不超 15 字）。
作品名存在 发布信息.md 的 `## 标题` 字段，由 gate_final.py 的 G4 判定。
两者的层级区分见 SKILL.md 第4步的对照表。

用法:
    python check_titles.py <发布分篇/书名目录> [--book-dir <抓取/书名目录>]

输入 <发布分篇>/_标题.json，结构:
    {"book": "书名",
     "parts": [{"no":1, "start":1, "end":30, "mp":"书名｜…"}, …]}

正文从 公众号-<作品名>/ 目录回读，文件首行是完整标题，空行后是正文。
钩子句从完整标题剥掉「作品名｜」前缀取得，由 hook_of() 单一实现。

输出逐篇逐条 PASS/WARN/FAIL/INFO，任一 FAIL 退出码 1，仅 WARN 退出码 0。

判据:
    T1 字数    钩子句 16-20（20 为死线），完整标题总长不超 40
    T2 书名前缀 完整标题必须以「书名｜」开头
    T3 序号污染 不得含「第N篇/第N章」，不得以裸数字开头
    T4 越界     钩子句里出现的名单人名须在该篇正文能找到
    T5 剧透     钩子句 6 字片段若只出现在本篇后 15% 正文，判泄漏
    T6 同质化   4 字片段命中 >=2 条告警，>=4 条判废（等价于原 4/8 的判废强度）
    T7 缺口     钩子句末 8 字无牵引词且不以问号感叹号结尾，仅提示（见文件末注释）
    T9 落盘一致 _标题.json 与 发布分篇 下的实际文件须一致：篇号连续、篇数相等、
                每篇首行等于 mp 字段、正文非空。手工改过文件而未改 json 会在此暴露
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gate_log import log

HOOK_MIN, HOOK_MAX = 16, 20
MP_MAX = 40
T6_WARN, T6_FAIL = 2, 4
SEP = '｜'


def hook_of(mp, work):
    """从公众号完整标题剥出纯钩子句。T2 保证前缀格式为「作品名｜」，
    剥错的情况会被门禁拦下，不会静默进入后续判据。切分与审阅脚本共用此函数。"""
    if work and mp.startswith(work + SEP):
        return mp[len(work) + 1:]
    return mp

ASK = ('怎么', '为何', '谁', '到底', '难道', '岂', '竟', '莫非', '哪里', '什么')
TURN = ('却', '可', '偏偏', '反而', '原来', '竟然', '才', '结果')
UNFIN = ('还没', '正要', '刚要', '直到', '等', '眼看', '就要')
TAIL_WORDS = ASK + TURN + UNFIN

# 常见姓氏表已废弃：首字为姓氏的 2-3 字片段误伤率过高（全家、成真、那天、张口 全被
# 判成人名），而 T4 的误判会直接阻断流程。改为只认 发布信息.md「主角名称」行的名单，
# 漏检边缘角色属可接受的漏，误判主要角色属不可接受的错，两者取舍取前者。
ORD = re.compile(r'第[0-9一二三四五六七八九十百]{1,3}[篇章节]')
LEAD_NUM = re.compile(r'^[0-9]{1,3}[.、]?')
PUNCT = r'[\s。！？，、；：…—""「」『』“”‘’（）()？！·]'


def clen(s):
    return len(re.sub(r'\s+', '', s))


def load_names(book_dir):
    """从 发布信息.md 的「主角名称」行取名字表。"""
    p = os.path.join(book_dir, '发布信息.md')
    if not os.path.exists(p):
        return []
    txt = open(p, encoding='utf-8').read()
    m = re.search(r'##\s*主角名称\s*\n+([^\n]+)', txt)
    if not m:
        return []
    return [x for x in re.split(r'[-—－\s、，,／/]+', m.group(1).strip()) if len(x) >= 2]


def load_work(book_dir):
    """从 发布信息.md 的 `## 标题` 字段取作品名，公众号前缀按它校验。

    文件夹名是原文名，不是作品名。混用会导致公众号前缀挂错书名，
    旧时雨、禁止虐待农村入两本曾因此挂上原名。
    """
    p = os.path.join(book_dir, '发布信息.md')
    if not os.path.exists(p):
        return ''
    txt = open(p, encoding='utf-8').read()
    m = re.search(r'##\s*标题\s*\n+([^\n]+)', txt)
    return m.group(1).strip() if m else ''


def load_parts(pub_dir):
    """回读公众号轨各篇正文用于 T4/T5。文件首行是完整标题，空行之后是正文。
    目录名带平台与仿写名，按「公众号-」前缀定位。"""
    out = {}
    if not os.path.isdir(pub_dir):
        return out
    subs = [d for d in os.listdir(pub_dir)
            if os.path.isdir(os.path.join(pub_dir, d)) and d.startswith('公众号-')]
    if not subs:
        return out
    d = os.path.join(pub_dir, subs[0])
    for fn in os.listdir(d):
        if not fn.endswith('.txt'):
            continue
        m = re.match(r'(\d+)\s', fn)
        if not m:
            continue
        raw = open(os.path.join(d, fn), encoding='utf-8').read()
        parts = raw.split('\n\n', 1)
        out[int(m.group(1))] = {'body': parts[1] if len(parts) > 1 else raw}
    return out


def frags(s, k):
    s = re.sub(PUNCT, '', s)
    return {s[i:i + k] for i in range(max(0, len(s) - k + 1))}


def check_disk(pub_dir, data, book):
    """T9 落盘一致性。json 是正本，磁盘文件是交付物，两者不一致时读者看到的东西
    与判定过的东西就不是同一个。这里做四件机械核对：目录存在、篇号连续、
    篇数相等、每篇首行等于该轨标题且正文非空。"""
    bad = []
    want = {}
    for p in data.get('parts', []):
        want[p.get('no')] = p
    if not want:
        return ['T9 _标题.json 无 parts，无法核对落盘文件']
    nums = sorted(want)
    if nums != list(range(1, len(nums) + 1)):
        bad.append('T9 篇号不连续：%s' % nums[:12])
    subs = [d for d in os.listdir(pub_dir)
            if os.path.isdir(os.path.join(pub_dir, d)) and d.startswith('公众号-')]
    if not subs:
        bad.append('T9 缺 公众号-* 目录')
        return bad
    d = os.path.join(pub_dir, subs[0])
    got = {}
    for fn in os.listdir(d):
        m = re.match(r'(\d+)\s', fn)
        if fn.endswith('.txt') and m:
            got[int(m.group(1))] = fn
    if sorted(got) != nums:
        bad.append('T9 公众号 篇号与 json 不等，磁盘 %s，json %s'
                   % (sorted(got)[:12], nums[:12]))
    for no in nums:
        if no not in got:
            continue
        raw = open(os.path.join(d, got[no]), encoding='utf-8').read()
        head, _, body = raw.partition('\n\n')
        t = (want[no].get('mp') or '').strip()
        if head.strip() != t:
            bad.append('T9 公众号 第%d篇 首行「%s」与 json「%s」不符'
                       % (no, head.strip()[:24], t[:24]))
        if not body.strip():
            bad.append('T9 公众号 第%d篇 正文为空' % no)
    return bad


def suspect_names(t, names):
    """钩子句里的疑似人名：只认 发布信息.md 名单。名单外的名字漏检属可接受漏，
    靠姓氏猜测会大量误伤常用词，不予采用。"""
    return set(x for x in names if x in t)


def load_all_names(book_dir):
    """读本书与兄弟书的「主角名称」名单，返回 (本书名单, 他书名单字典)。

    只靠本书名单判不了挂错书：错名里带的人名多半属于别的书，本书名单里根本没有，
    直接查本书会一律 INFO 放过。所以要横向比一遍同批其他书的名单。
    """
    mine, others = [], {}
    root = os.path.dirname(os.path.abspath(book_dir))
    me = os.path.basename(os.path.abspath(book_dir))
    if not os.path.isdir(root):
        return mine, others
    for d in sorted(os.listdir(root)):
        p = os.path.join(root, d, '发布信息.md')
        if not os.path.isfile(p):
            continue
        ns = load_names(os.path.join(root, d))
        if not ns:
            continue
        if d == me:
            mine = ns
        else:
            others[d] = ns
    return mine, others


def check_work(work, mine, others):
    """T8 挂错书检查。判据只看人名，因为人名是可枚举的实体。

    三档：
      仿写名含本书人名      PASS
      仿写名含他书人名      FAIL，挂错书
      仿写名不含任何名单人名 INFO，判不了，交人工看 publish_split.py 的三行并排

    抓的就是这一类：旧时雨曾挂「和离三年她成了太奶奶辈」，词面全是宅斗味，
    但人名与故事都指向另一本。只要名字里带了别家的主角名，这条必拦。
    卖点写错（名里无人名，却写了正文没有的事）不是实体，判不了，归人工。
    """
    if not work:
        return ['INFO'], ['T8 无仿写名，跳过']
    hit_mine = [x for x in mine if x in work]
    if hit_mine:
        return ['PASS'], ['T8 人名属本书 %s' % '、'.join(hit_mine)]
    for src, ns in others.items():
        hit_other = [x for x in ns if x in work]
        if hit_other:
            return ['FAIL'], ['T8 仿写名含《%s》的人名 %s，挂错书'
                              % (src, '、'.join(hit_other))]
    return ['INFO'], ['T8 仿写名不含名单人名，判不了挂错书，请人工对照三行']


def check_one(mp, book, body, names):
    """返回 (等级列表, 说明列表)。等级取值 PASS/WARN/FAIL/INFO。
    mp 为公众号完整标题，所有内容判据一律落在剥掉作品名前缀后的钩子句身上。"""
    lv, why = [], []
    if not mp:
        return ['FAIL'], ['空钩子句']
    n = clen(mp)
    hook = hook_of(mp, book)
    hn = clen(hook)
    if hn < HOOK_MIN:
        lv.append('WARN'); why.append('T1 钩子句 %d 字，少于 %d' % (hn, HOOK_MIN))
    elif hn > HOOK_MAX:
        lv.append('FAIL'); why.append('T1 钩子句 %d 字，超 %d 死线' % (hn, HOOK_MAX))
    elif n > MP_MAX:
        lv.append('FAIL'); why.append('T1 总长 %d 字，超 %d' % (n, MP_MAX))
    else:
        lv.append('PASS'); why.append('T1 钩子 %d 字，总 %d 字' % (hn, n))
    if mp.startswith(book + SEP):
        lv.append('PASS'); why.append('T2 书名前置')
    else:
        lv.append('FAIL'); why.append('T2 缺「%s%s」前缀' % (book, SEP))
    if ORD.search(hook) or LEAD_NUM.match(hook):
        lv.append('FAIL'); why.append('T3 含序号')
    else:
        lv.append('PASS'); why.append('T3 无序号')
    cand = suspect_names(hook, names)
    miss = [x for x in cand if x not in body]
    if miss:
        lv.append('FAIL'); why.append('T4 人名越界 %s' % '、'.join(sorted(miss)[:3]))
    else:
        lv.append('PASS'); why.append('T4 人名可溯')
    cut = int(len(body) * 0.85)
    leak = [f for f in frags(hook, 6) if f in body[cut:] and f not in body[:cut]]
    if leak:
        lv.append('FAIL'); why.append('T5 剧透 %s' % leak[0])
    else:
        lv.append('PASS'); why.append('T5 无剧透')
    tail = re.sub(PUNCT, '', hook)[-8:]
    if hook.rstrip().endswith(('？', '?', '！', '!')) or any(w in tail for w in TAIL_WORDS):
        lv.append('PASS'); why.append('T7 句尾有牵引')
    else:
        lv.append('INFO'); why.append('T7 句尾无牵引词，人工看一眼')
    return lv, why


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        print('用法: python check_titles.py <发布分篇/书名目录> [--book-dir <抓取/书名目录>]')
        return 2
    pub_dir = args[0]
    book_dir = None
    if '--book-dir' in sys.argv:
        book_dir = sys.argv[sys.argv.index('--book-dir') + 1]
    tj = os.path.join(pub_dir, '_标题.json')
    if not os.path.exists(tj):
        print('找不到 %s' % tj)
        return 2
    data = json.load(open(tj, encoding='utf-8'))
    # 作品名以 发布信息.md 的 `## 标题` 字段为准，其次取 _标题.json 的 work，
    # 最后才退回 book（原文名）。顺序不能反：文件夹名是原文名，挂上去就是错名。
    book = ''
    if book_dir:
        book = load_work(book_dir)
    if not book:
        book = data.get('work') or data.get('book') or ''
    names = load_names(book_dir) if book_dir else []
    parts = load_parts(pub_dir)
    if not parts:
        print('发布分篇 下没有 公众号-* 目录或 .txt，先跑 publish_split.py --write')
        return 2
    # T8 挂错书检查：横向比同批其他书的人名名单
    mine, others = load_all_names(book_dir) if book_dir else ([], {})
    wlv, wwhy = check_work(book, mine, others)
    rows = []
    for p in data.get('parts', []):
        no = p.get('no')
        body = parts.get(no, {}).get('body', '')
        mp = p.get('mp', '')
        lv, why = check_one(mp, book, body, names)
        rows.append({'no': no, 't': mp, 'hook': hook_of(mp, book), 'lv': lv, 'why': why})
    # T6 同质化只统计钩子句本身，剔除作品名前缀。
    # 作品名是识别标签，同一本书下必然重复，把它计进来会让任何一本书都恒定判废。
    # 阈值 2/4 等价于原 4/8 的判废强度（原口径每篇钩子被计两次）。
    allt = [r['hook'] for r in rows if r['hook']]
    cnt = {}
    for t in allt:
        for f in frags(t, 4):
            cnt[f] = cnt.get(f, 0) + 1
    print('| 篇 | 钩子句 | 字 | 判定 | 说明 |')
    print('|---|---|---|---|---|')
    nf = nw = 0
    for r in rows:
        if 'FAIL' in r['lv']:
            st, nf = 'FAIL', nf + 1
        elif 'WARN' in r['lv']:
            st, nw = 'WARN', nw + 1
        else:
            st = 'PASS'
        t = r['t'].replace('|', '｜')
        note = '；'.join(x for x in r['why'] if x.startswith(('T4', 'T5')) and x.split()[0] + ' ' in x
                         and not x.endswith(('可溯', '无剧透')))
        print('| %d | %s | %d | %s | %s |' % (r['no'], t, clen(r['t']), st, note or '-'))
    hot = sorted([(f, c) for f, c in cnt.items() if c >= T6_WARN], key=lambda x: -x[1])
    print('')
    print('合计 %d 条 | FAIL %d | WARN %d' % (len(rows), nf, nw))
    if hot:
        print('T6 4 字片段命中 >=%d 条：%s'
              % (T6_WARN, '、'.join('%s×%d' % (f, c) for f, c in hot[:10])))
        if any(c >= T6_FAIL for _, c in hot):
            print('T6 FAIL：存在命中 >=%d 条的片段，整批同质化' % T6_FAIL)
            nf += 1
    else:
        print('T6 4 字片段无命中 >=%d 条' % T6_WARN)
    if allt:
        me = sum(1 for t in allt if '我' in t)
        print('含「我」比例 %.0f%%（仅报告，不判废）' % (me * 100.0 / len(allt)))
    print('')
    print('T8 %s | %s' % ('仿写名 ' + book if book else '(无仿写名)', '；'.join(wwhy)))
    if 'FAIL' in wlv:
        nf += 1
    disk = check_disk(pub_dir, data, book)
    for x in disk:
        print('FAIL ' + x)
    if disk:
        nf += len(disk)
    else:
        print('T9 落盘一致：%d 篇，首行与正文均对得上' % len(data.get('parts', [])))
    if book_dir and os.path.basename(os.path.normpath(pub_dir)) == '发布分篇' \
            and '--no-chain' not in sys.argv:
        import gate_log
        if not gate_log.has_any(book_dir, '第6步 发布分篇'):
            print('FAIL 缺「第6步 发布分篇」记录，标题已生成但切分未经 publish_split.py '
                  '写盘，先跑该步（存量产物可加 --no-chain 只查标题）')
            nf += 1
    if nf == 0 and book_dir:
        log(book_dir, '第6步 标题', 'check_titles.py', tj,
            'PASS(%dWARN)' % nw if nw else 'PASS', 'T1-T9')
    return 1 if nf else 0


def _selftest():
    book = '真千金爹味太重'
    body = ('老翁我今年五十八。陆振邦指着我骂，我反手停了大哥的卡。程煜咬紧牙关不肯认错。'
            '三日后生日宴上，一群老顽童穿红大褂贺寿而来，满场小辈跪了一地。')
    names = ['陆振邦', '程煜', '沈予泽']
    cases = [
        # (公众号完整标题, 期望判定)。除缺前缀那条外，均由书名+分隔符+钩子句拼成。
        (book + SEP + '穿成真千金那天，我进门就把全家训了一遍', 'PASS'),
        (book + SEP + '穿成真千金那天我进门就把全家都训了一遍啊啊', 'FAIL'),  # 21 字超死线
        ('穿成真千金那天，我进门槛就把全家训了一遍啊', 'FAIL'),              # 缺书名前缀
        (book + SEP + '第3篇 穿成真千金那天，全家都挨了我一顿训', 'FAIL'),    # 序号
        (book + SEP + '3 穿成真千金那天，全家都挨了我一顿教训', 'FAIL'),      # 裸数字开头
        (book + SEP + '沈予泽踹翻我书桌那天，我给他家长打了电话', 'FAIL'),    # 名单内名字不在本篇
        (book + SEP + '陆振邦指着我骂那天，我反手停了他的卡', 'PASS'),        # 人名可溯
        (book + SEP + '满场小辈跪了一地那天，我只想扶一把太爷', 'FAIL'),      # 尾段剧透
        ('', 'FAIL'),                                                        # 空标题
        (book + SEP + '镜片厚得像酒盅，我张口就是一顿说教', 'PASS'),
        (book + SEP + '镜片厚得像酒盅', 'WARN'),                              # 7 字太短
    ]
    bad = []
    for mp, want in cases:
        got, why = check_one(mp, book, body, names)
        st = 'FAIL' if 'FAIL' in got else ('WARN' if 'WARN' in got else 'PASS')
        if st != want:
            bad.append('%s 期望%s 实得%s | %s' % (mp or '(空)', want, st, '；'.join(why)))
    if hook_of(book + SEP + '测试钩子文本', book) != '测试钩子文本':
        bad.append('hook_of 剥前缀失效')
    if hook_of('不带前缀的钩子文本', book) != '不带前缀的钩子文本':
        bad.append('hook_of 无前缀时应原样返回')
    if (T6_WARN, T6_FAIL) != (2, 4):
        bad.append('T6 单轨阈值应为 2/4，实得 %s/%s' % (T6_WARN, T6_FAIL))
    # 钩子合规但整条标题超 40：须由总长上限拦下，不能靠钩子字数误判
    long_book = '这是一个故意写得很长的作品名专门用来测总长上限的那本书'
    got, why = check_one(long_book + SEP + '镜片厚得像酒盅，我张口就是一顿说教',
                         long_book, body, names)
    if 'FAIL' not in got or not any('总长' in x for x in why):
        bad.append('T1 总长上限失效：%s' % '；'.join(why))
    if clen('a b　c') != 3:
        bad.append('字数口径错：clen("a b　c") 应 3 实 %d' % clen('a b　c'))
    # T4 名单外的名字漏检可接受，名单内的必须抓到
    if '陆振邦' not in suspect_names('陆振邦指着我骂那天', names):
        bad.append('名单识别失效：陆振邦 未被识别')
    if suspect_names('全家指着我骂那天', names):
        bad.append('名单误伤：全家 被当成人名')
    # T8 挂错书：四条断言
    mine = ['陆振邦', '程煜', '沈予泽']
    others = {'旧时雨': ['姜蕴', '裴照', '沈渡'], '禁止虐待农村入': ['周铁', '沈放', '沈越']}
    wl, _ = check_work('穿成真千金她反手当了爹', mine, others)
    if 'INFO' not in wl:
        bad.append('T8 语义错：书名不含人名时应判 INFO 交人工')
    wl, _ = check_work('陆振邦的爹味日常', mine, others)
    if 'PASS' not in wl:
        bad.append('T8 失效：本书人名未被识别为 PASS')
    wl, _ = check_work('姜蕴和离三年', mine, others)
    if 'FAIL' not in wl:
        bad.append('T8 失效：外书人名未被拦下')
    wl, _ = check_work('', mine, others)
    if 'INFO' not in wl:
        bad.append('T8 空名未跳过')
    # T9 落盘一致：临时造一套公众号目录，逐个注入不一致
    import shutil, tempfile
    d = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(d, '公众号-测试书'))
        data = {'parts': [{'no': 1, 'mp': '测试书｜甲乙丙丁戊己庚辛壬癸'},
                          {'no': 2, 'mp': '测试书｜子丑寅卯辰巳午未申酉'}]}
        for p in data['parts']:
            open(os.path.join(d, '公众号-测试书', '%02d %s.txt' % (p['no'], p['mp'])),
                 'w', encoding='utf-8').write(p['mp'] + '\n\n' + '正文内容。' * 10 + '\n')
        if check_disk(d, data, '测试书'):
            bad.append('T9 一致时应无告警：%s' % check_disk(d, data, '测试书'))
        # 首行被改
        open(os.path.join(d, '公众号-测试书', '%02d %s.txt' % (1, data['parts'][0]['mp'])),
             'w', encoding='utf-8').write('被改过的标题\n\n正文。\n')
        if not any('首行' in x for x in check_disk(d, data, '测试书')):
            bad.append('T9 首行不符未捕获')
        # 篇号缺一篇
        os.remove(os.path.join(d, '公众号-测试书', '%02d %s.txt' % (2, data['parts'][1]['mp'])))
        if not any('篇号' in x for x in check_disk(d, data, '测试书')):
            bad.append('T9 篇数不等未捕获')
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if bad:
        print('SELFTEST FAIL')
        for x in bad:
            print('  ' + x)
        return 1
    print('SELFTEST PASS')
    return 0


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        sys.exit(_selftest())
    sys.exit(main())

# T7 为什么只给 INFO 不给 WARN：词表只能覆盖疑问、转折、未完成三类措辞，覆盖不到
# 「结果反常」这一大类的收尾（他脸都绿了 / 我把他的卡停了）。实测两条合格的原创钩子句
# 均被判无牵引，说明若作门禁会逼着所有钩子句改写成问句，反而把 T6 同质化推高。
# 所以保留判据输出供人工看，不参与退出码。
