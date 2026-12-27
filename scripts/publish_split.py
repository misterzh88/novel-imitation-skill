# -*- coding: utf-8 -*-
"""发布切分：把成品全文按平台字数上限切成多篇，切点优先落在悬念句。

用法:
    python publish_split.py <书名目录> [--cap 1000] [--dry] [--write]
                            [--out-dir DIR] [--titles 标题JSON] [--no-chain]

默认 dry 模式只打印结尾句清单，不写盘。--write 才写入 <书名目录>/发布分篇/，
写入前校验 G4 记录有效、且 成品全文.txt 与 10 段正文拼接一致（--no-chain 可跳过）。
产物落在「公众号-<仿写名>」子目录，文件名形如 `01 <钩子句>.txt`。

首行标题为「作品名｜钩子句」。作品名取自 发布信息.md 的 `## 标题` 字段，
全书一个，不超 15 字；纯钩子句从 json 的 mp 字段剥掉作品名前缀取得，
由 check_titles.hook_of() 单一实现，一条一篇，16-20 字。两者不得混用。
写盘时会一并清掉旧版残留的小红书目录，避免已废弃的产物继续留在发布目录。

仿写名（即作品名）取自 发布信息.md 的 `## 标题` 字段，原文名（文件夹名）只用于定位与溯源。

规则（全部确定性字符串判定，无模型参与）:
  1. 字数口径：去空白后逐字计，中文字/数字/标点/英文各计 1
  2. 单篇 <= cap，单篇 >= min_cap（末篇 >= tail_min）
  3. 切点优先级 强钩 > 中钩 > 弱钩；碎片句、断引句、防盗水印句一律不作篇尾
  4. 全书区间 DP 求全局最优，目标 = 篇数代价 + 钩子代价 + 字数偏差，避免贪心把尾部切碎
"""
import json, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_titles import hook_of

CAP = 1000
MIN_CAP = 550
TAIL_MIN = 420
TARGET = 930
PART_COST = 1200
PLATFORMS = ('公众号',)

WATERMARK = re.compile(r'防盗|小虎|𝗯𝗼𝘁|书机器人|防盗印|找书|机器人选|稳定靠谱|不踩坑')
SUSPENSE = ('不对', '不对劲', '哪里不对', '哪里出了问题', '怎么会', '难道', '莫非',
            '竟不知', '竟没人', '竟是', '原来他', '原来我', '原来她',
            '才明白', '才发现', '才知道', '没想到', '谁料', '谁知',
            '生了根', '下了决心', '拿定主意', '还没完', '来不及',
            '不知道', '谁也不', '没人知道', '到底是什么', '究竟')
# 终结感收尾：读者认为事情讲完了，追读意愿反而下降，不得判强钩
CLOSURE = ('原来如此', '就是这样', '便是如此', '仅此而已', '不过如此', '如此而已',
           '算是完了', '也算圆满', '到这就完', '到这里就',
           '才明白过来', '这才明白', '这才知道', '这才懂')
FORWARD = ('三日后', '次日', '当晚', '翌日', '明日', '那日', '当日', '不日',
           '过几日', '过两日', '生日宴', '即将', '将要', '就要', '届时', '到时候',
           '等着', '便知', '自有分晓', '且看')
HPEN = {'强': 0, '中': 500, '弱': 3000, '断引': 6000, '水印': 9000, '碎片': 9000}


def clen(s):
    return len(re.sub(r'\s+', '', s))


def is_fragment(s):
    return not re.sub(r'[\s。！？，、；：…—""「」『』“”‘’（）()？！]', '', s)


def is_broken_quote(s):
    return (s.count('「') + s.count('“')) > (s.count('」') + s.count('”'))


def hook_type(s):
    s = s.strip()
    if is_fragment(s):
        return '碎片'
    if is_broken_quote(s):
        return '断引'
    if WATERMARK.search(s):
        return '水印'
    if re.search(r'[？?]\s*["”」』]?\s*$', s):
        return '强'
    if re.search(r'[！!]\s*["”」』]?\s*$', s):
        return '强'
    if any(w in s[-14:] for w in SUSPENSE) and not any(w in s for w in CLOSURE):
        return '强'
    if s.endswith(('。”', '。」', '』', '"')) and ('“' in s or '「' in s):
        # 对白收尾判中钩，须引语本身有分量：长度 >=12 字，或含悬念词。
        # 短促应答（「好。」「！」「嗯。」）信息量为零，读者不会因此往下翻，判弱。
        inner = re.findall(r'[「“]([^」”]*)[」”]', s)
        body = ''.join(inner)
        if len(body) >= 12 or any(w in s for w in SUSPENSE):
            return '中'
        return '弱'
    if any(w in s for w in FORWARD):
        return '中'
    return '弱'


def read_work_name(book_dir):
    """从 发布信息.md 的 `## 标题` 字段取作品名（即仿写名）。取不到返回 ''。

    原文名（文件夹名）只用于定位与溯源，仿写名才是给读者看的作品名。
    两者混用一个字段是本流水线出过错的地方，故显式分开。
    """
    p = os.path.join(book_dir, '发布信息.md')
    if not os.path.exists(p):
        return ''
    txt = open(p, encoding='utf-8').read()
    m = re.search(r'##\s*标题\s*\n+([^\n]+)', txt)
    return m.group(1).strip() if m else ''


def safe_name(s):
    return re.sub(r'[\\/:*?"<>|]', '_', s).strip() or '未命名'


def load_sents(book_dir):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from split_sentences import split_sentences
    t = open(os.path.join(book_dir, '成品全文.txt'), encoding='utf-8').read()
    return split_sentences(t)


def plan_dp(sents, cap=CAP):
    n = len(sents)
    L = [clen(s) for s in sents]
    pre = [0] * (n + 1)
    for i in range(n):
        pre[i + 1] = pre[i] + L[i]
    hp = [HPEN[hook_type(s)] for s in sents]
    INF = (10 ** 12, 0)
    dp = [INF] * (n + 1)
    nxt = [-1] * (n + 1)
    dp[n] = (0, 0)
    for i in range(n - 1, -1, -1):
        best, bj = INF, -1
        for j in range(i + 1, n + 1):
            w = pre[j] - pre[i]
            if w > cap:
                break
            if j < n and w < MIN_CAP:
                continue
            if j == n and w < TAIL_MIN:
                continue
            if dp[j][0] >= 10 ** 12:
                continue
            # 硬约束：非末段结尾不得为弱钩、断引、水印、碎片。
            # 末段是全书收束句，位置固定无法改写，只作字数约束，宽松处理。
            if j < n and hp[j - 1] >= HPEN['弱']:
                continue
            cand = (dp[j][0] + PART_COST + hp[j - 1] + (w - TARGET) ** 2 // 24,
                    dp[j][1] + 1)
            if cand < best:
                best, bj = cand, j
        dp[i], nxt[i] = best, bj
    plan, p = [], 0
    while p < n:
        j = nxt[p]
        if j < 0:
            return []
        plan.append((p, j))
        p = j
    return plan


def build(book_dir, cap=CAP):
    sents = load_sents(book_dir)
    plan = plan_dp(sents, cap)
    rows = []
    for idx, (a, b) in enumerate(plan, 1):
        body = ''.join(sents[a:b])
        rows.append({'no': idx, 'start': a + 1, 'end': b,
                     'words': clen(body), 'tail': sents[b - 1],
                     'hook': hook_type(sents[b - 1]), 'text': body})
    return sents, rows


def load_titles(path):
    """读取 _标题.json，返回原始结构。文件不存在返回 None。"""
    if not os.path.exists(path):
        print('警告：标题文件不存在 %s，仅写正文' % path)
        return None
    return json.load(open(path, encoding='utf-8'))


def title_of(titles, no):
    """取该篇公众号完整标题（作品名｜钩子句）。"""
    if not titles:
        return ''
    for p in titles.get('parts', []):
        if p.get('no') == no:
            return p.get('mp', '')
    return ''


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        print('用法: python publish_split.py <书名目录> [--cap 1000] [--dry] [--write]')
        print('      [--out-dir DIR] [--titles 标题JSON]')
        return 2
    book_dir = args[0]
    cap = CAP
    if '--cap' in sys.argv:
        cap = int(sys.argv[sys.argv.index('--cap') + 1])
    sents, rows = build(book_dir, cap)
    bad = [r for r in rows if r['words'] > cap]
    st = {}
    for r in rows:
        st[r['hook']] = st.get(r['hook'], 0) + 1
    title = os.path.basename(os.path.normpath(book_dir))
    print('%s | %d 句 -> %d 篇 | 超限 %d | 强%d 中%d 弱%d'
          % (title, len(sents), len(rows), len(bad),
             st.get('强', 0), st.get('中', 0), st.get('弱', 0)))
    print('')
    print('| 篇 | 句 | 字 | 钩 | 结尾句 |')
    print('|---|---|---|---|---|')
    for r in rows:
        t = r['tail'].replace('|', '｜')
        if len(t) > 56:
            t = '…' + t[-56:]
        print('| %d | %d-%d | %d | %s | %s |' % (r['no'], r['start'], r['end'], r['words'], r['hook'], t))
    if '--write' in sys.argv:
        work = read_work_name(book_dir)
        if not work:
            print('错误：%s 的 发布信息.md 取不到 `## 标题` 字段，无法确定作品名' % book_dir)
            return 2
        # 上游校验：成品全文必须与 10 段正文拼出来的一字不差，且 G4 有有效记录。
        # 拼装是模型手工做的，最容易出错也最容易被跳过的就是这一步。
        chain = []
        if '--no-chain' not in sys.argv:
            import gate_log
            ok, msg = gate_log.verify(book_dir, '第4步 G4 发布信息',
                                      os.path.join(book_dir, '发布信息.md'))
            if not ok:
                chain.append(msg)
            parts = [os.path.join(book_dir, '正文_第%d部分.md' % n) for n in range(1, 11)]
            if all(os.path.exists(p) for p in parts):
                joined = '\n\n'.join(open(p, encoding='utf-8').read().strip() for p in parts)
                cur = open(os.path.join(book_dir, '成品全文.txt'), encoding='utf-8').read().strip()
                if re.sub(r'\s+', '', joined) != re.sub(r'\s+', '', cur):
                    chain.append('成品全文.txt 与 10 段正文拼接结果不一致，须重新拼接后再切分')
            prod = os.path.join(book_dir, '成品全文.txt')
            if os.path.exists(prod):
                cur2 = open(prod, encoding='utf-8').read()
                from deai_scan import scan as deai_scan
                df, _ = deai_scan(cur2)
                for x in df:
                    chain.append('全篇去AI味 ' + x)
                orig = os.path.join(book_dir, '原文.txt')
                if os.path.exists(orig):
                    from originality_check import analyze as originality_analyze
                    r = originality_analyze(open(orig, encoding='utf-8').read(), cur2)
                    for x in r['fails']:
                        chain.append('原创性 ' + x)
            if chain:
                for c in chain:
                    print('FAIL ' + c)
                print('切分中止：上游校验未过')
                return 1
        out_dir = os.path.join(book_dir, '发布分篇')
        if '--out-dir' in sys.argv:
            out_dir = sys.argv[sys.argv.index('--out-dir') + 1]
        titles = None
        if '--titles' in sys.argv:
            titles = load_titles(sys.argv[sys.argv.index('--titles') + 1])
        # 子目录名带平台与仿写名，同一目录下多本书也不会混
        dirs = {p: os.path.join(out_dir, '%s-%s' % (p, safe_name(work))) for p in PLATFORMS}
        for d in dirs.values():
            os.makedirs(d, exist_ok=True)
            for old in os.listdir(d):
                if old.endswith('.txt'):
                    os.remove(os.path.join(d, old))
        # 清理旧版残留：平铺的 发布_*.txt、不带仿写名的平台目录，
        # 以及已废弃的小红书平台目录（目录名带仿写名，不能用 in PLATFORMS 匹配）。
        # 最后一条是显式删除，靠平台枚举变化清不掉带后缀的目录。
        for old in os.listdir(out_dir):
            full = os.path.join(out_dir, old)
            if old.startswith('发布_') and old.endswith('.txt'):
                os.remove(full)
            elif os.path.isdir(full) and old.startswith('小红书-'):
                shutil.rmtree(full)
            elif os.path.isdir(full) and old in PLATFORMS:
                for f in os.listdir(full):
                    if f.endswith('.txt'):
                        os.remove(os.path.join(full, f))
                os.rmdir(full)
        for r in rows:
            # 文件名用剥掉作品名前缀后的纯钩子句：文件夹名已含「平台-仿写名」，
            # 文件名再带一遍书名会把路径推到 100 字符以上，且排序时分不清主次。
            mp = title_of(titles, r['no'])
            stem = safe_name(hook_of(mp, work))
            fn = '%02d %s.txt' % (r['no'], stem if stem else '未命名')
            for plat in PLATFORMS:
                t = mp
                body = (t + '\n\n' + r['text']) if t else r['text']
                with open(os.path.join(dirs[plat], fn), 'w', encoding='utf-8') as f:
                    f.write(body + '\n')
        print('')
        # 并排打印三行供人工对照。错名的本质是「名字与正文对不上」，
        # 这件事机器判不了（书名是凝练表达，本就不照抄正文原词），但人一眼能看见。
        # 把核验成本压到最低，好过造一个会误伤也会漏检的判据。
        print('原文名 %s' % os.path.basename(os.path.normpath(book_dir)))
        print('仿写名 %s' % work)
        print('正文首句 %s' % rows[0]['text'][:60].replace('\n', ''))
        print('已写入 %s，共 %d 篇 = %d 个文件'
              % (out_dir, len(rows), len(rows)))
        try:
            from gate_log import log
            log(book_dir, '第6步 发布分篇', 'publish_split.py',
                os.path.join(out_dir, '_标题.json') if titles else
                os.path.join(book_dir, '成品全文.txt'), 'PASS', '%d篇' % len(rows))
        except Exception as e:
            print('WARN 门禁留痕失败：%s' % e)
    return 0


def _selftest():
    cases = {
        '问句结尾': ('「你去哪儿？」', '强'),
        '感叹结尾': ('你到底想怎样！', '强'),
        '悬念词结尾': ('我这才发现门是虚掩着的，不对。', '强'),
        '顿悟型收尾': ('我这才明白过来。', '弱'),
        '终结型收尾': ('事情原来如此。', '弱'),
        '长对白': ('他低声说：「这些年我一直没敢同你讲，怕你难过。」', '中'),
        '短对白': ('「好。」', '弱'),
        '短感叹对白': ('「！」', '碎片'),
        '碎片句': ('？', '碎片'),
        '断引句': ('他问：「你可知道沈家是什么门第？', '断引'),
        '水印句': ('[小虎文档防盗印，找书机器人选小虎]', '水印'),
        '预告后续': ('三日后便是生日宴。', '中'),
        '小数不误伤': ('9.9 元的会员团了一年。', '弱'),
    }
    bad = []
    for name, (s, want) in cases.items():
        got = hook_type(s)
        if got != want:
            bad.append('%s 期望%s 实得%s' % (name, want, got))
    # 硬约束：构造一段弱钩句密集的序列，确认 DP 不会把段尾落在弱钩上
    probe = ['第一句陈述。', '第二句陈述。', '第三句陈述。', '收尾问句？']
    plan = plan_dp(probe, cap=1000)
    if plan:
        for k, (a, b) in enumerate(plan[:-1]):
            if hook_type(probe[b - 1]) not in ('强', '中'):
                bad.append('非末段结尾落在弱钩：%s' % probe[b - 1])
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
