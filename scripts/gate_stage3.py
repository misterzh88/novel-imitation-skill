# -*- coding: utf-8 -*-
"""G3 阶段3句槽与AI味门禁。
用法: python gate_stage3.py <句槽.json> <正文片段.txt> [--start A --end B] [--no-chain] | --selftest
--start/--end 为该片段对应的原文句号范围（1起，含端点），缺省为全文。
--no-chain 跳过上游第0步与G2记录校验（只用于存量产物）。PASS 后自动追加门禁记录。
FAIL 退出码1。
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from split_sentences import split_sentences
from gate_log import log, verify
from deai_scan import scan as deai_scan

BLACKLIST = [
    r"不是[^。！？，]{0,12}而是", r"像[^。！？]{0,10}一样", r"仿佛", r"好像",
    r"这一刻", r"突然意识到", r"终于明白", r"一股复杂的情绪", r"某种说不清",
    r"无法言喻", r"五味杂陈", r"嘴角勾起", r"喉结滚动", r"指尖发白",
    r"心脏漏了一拍", r"心口像被针扎", r"胸口发紧", r"心底最柔软",
    r"眼眶一热", r"鼻子一酸", r"心里泛起", r"一股暖流", r"心防",
    r"心墙", r"破碎感", r"宿命感", r"少年感", r"空气凝固", r"时间静止",
    r"世界安静下来", r"眼底闪过", r"眸",
]
SIMILE = re.compile(r"像|仿佛|好像|宛如|如同")
QUOTE = "“「『”』」’'"
# 句首章节序号只查阿拉伯数字形态（1 / 01 / 12 后紧跟正文字符）。
# 中文数词开头（一具身子 / 七尺男儿 / 三日后 / 九块九）在小说正文里天然合法，
# 无法用词表确定性区分，故不在此判定；中文序号由 clean_source.py 在源头清洗消除。
# 排除小数点与千分位：9.9 元 / 3,000 人不算序号。
# 带点号形态 4.韩磊 也计入；判据为点号后紧跟非数字非空白字符。
ORD_HEAD = re.compile(r"^([0-9]{1,3})(?:[.、](?=[^0-9\s])|(?![0-9.,，。！？、；：…—\s]))")
# 具名物体与场景词：正向具体性判据。抽象稿命中为零，正常小说每句至少一个。
CONCRETE = (
    "门", "窗", "桌", "椅", "袖", "杯", "碗", "纸", "笔", "手机", "车", "楼", "街", "路",
    "床", "灯", "雨", "雪", "风", "饭", "钱", "包", "钥匙", "烟", "酒", "帘", "墙", "地板",
    "办公室", "前台", "车库", "走廊", "楼梯", "厨房", "客厅", "医院", "学校", "车站", "工位",
    "殿", "阁", "院", "亭", "廊", "轩", "榻", "案", "烛", "茶", "剑", "刀", "马", "轿",
    "簪", "玉", "帕", "扇", "裙", "靴", "桥", "河", "山", "林", "寺", "宫", "府", "宅",
    "巷", "铺", "客栈", "酒楼", "房间",
)

def _grams(text, n=10):
    return {text[i:i + n] for i in range(len(text) - n + 1)} if len(text) >= n else set()

def _ord_head(text):
    """返回句首阿拉伯数字序号；非序号返回 None"""
    if not text:
        return None
    m = ORD_HEAD.match(text)
    return m.group(1) if m else None

def check(orig_sents, new_text):
    fails, warns = [], []
    df, dw = deai_scan(new_text)
    fails.extend('去AI味 ' + x for x in df)
    warns.extend('去AI味 ' + x for x in dw)
    new_sents = split_sentences(new_text)
    n_o, n_n = len(orig_sents), len(new_sents)
    if n_o != n_n:
        fails.append("句数不等：原文%d句，新文%d句，必须严格1:1，禁止增删拆并" % (n_o, n_n))
        return fails, warns
    total = max(n_n, 1)
    viol = sum(1 for o, s in zip(orig_sents, new_sents)
               if o["len"] >= 6 and (len(s) < o["len"] * 0.7 or len(s) > o["len"] * 1.3))
    vr = viol / total
    if vr > 0.2:
        fails.append("句长超限句占比%.0f%%（阈值20%%，新句须为原句0.7-1.3倍）" % (vr * 100))
    elif vr > 0.1:
        warns.append("句长超限句占比%.0f%%" % (vr * 100))
    od = sum(1 for o in orig_sents if o["dialogue"]) / total
    nd = sum(1 for s in new_sents if any(q in s for q in QUOTE)) / total
    if abs(od - nd) > 0.05:
        warns.append("对白句占比差%.0f%%（原%.0f%%，新%.0f%%），对白槽应对应对白" % (abs(od - nd) * 100, od * 100, nd * 100))
    joined = "".join(new_sents)
    hits = sum(len(re.findall(p, joined)) for p in BLACKLIST)
    if hits / total * 100 >= 8:
        fails.append("AI味黑名单命中%d处（每百句%.0f处，阈值8）" % (hits, hits / total * 100))
    elif hits / total * 100 >= 3:
        warns.append("AI味黑名单命中%d处，白描优先" % hits)
    sm = len(SIMILE.findall(joined))
    if sm / total * 100 >= 6:
        fails.append("比喻词命中%d处（每百句%.0f处，阈值6，非核心意象禁比喻）" % (sm, sm / total * 100))
    elif sm / total * 100 >= 2:
        warns.append("比喻词命中%d处" % sm)
    otext = "".join(o["text"] for o in orig_sents)
    ov = sum(1 for g in _grams(otext) if g in joined)
    if ov > 2:
        fails.append("原文10字连续片段照搬%d处（阈值2，禁止照搬原剧情）" % ov)
    elif ov > 0:
        warns.append("原文10字连续片段重合%d处" % ov)
    conc = sum(len(re.findall(re.escape(w), joined)) for w in CONCRETE)
    cd = conc / total
    if cd < 0.3:
        fails.append("具体细节缺失：具名物体场景词每句%.2f个（阈值0.3，全文%d处），禁纯抽象概括" % (cd, conc))
    elif cd > 4:
        fails.append("具体词堆砌：每句%.1f个（阈值4），禁清单式堆砌" % cd)
    # 章节序号污染：句首序号必须与原文一致，原无新有判污染，原新皆有判原文未清洗
    polluted, dirty_src = [], []
    for i, (o, s) in enumerate(zip(orig_sents, new_sents), 1):
        no, nn = _ord_head(o["text"]), _ord_head(s)
        if nn and not no:
            polluted.append("第%d句[%s]%s" % (i, nn, s[:14]))
        elif nn and no:
            dirty_src.append(i)
    if polluted:
        fails.append("句首章节序号污染%d处，原文该句无序号：%s" % (len(polluted), "；".join(polluted[:5])))
    if dirty_src:
        fails.append("原文未清洗：%d处原文句首自带序号且被照抄（第%s句），须先跑 clean_source.py"
                     % (len(dirty_src), "、".join(str(x) for x in dirty_src[:6])))
    return fails, warns

def main():
    if "--selftest" in sys.argv:
        orig = ("他推开房门走进屋里。她背对着他站在窗边。窗外的雨一直没有停。"
                "他叫了一声她的名字。她没有回头，只是把窗帘拉上了。屋子里安静得有些过分。"
                "他把外套脱下来搭在椅背上。她说今天不想说话。他点点头，坐到了桌子旁边。"
                "窗外的雨声渐渐大了。")
        from split_sentences import analyze
        sents = analyze(orig)
        new = ("周先生推门进了办公室。林小姐背对众人守在前台。外面的雪下个不停。"
               "周先生喊了一声她的昵称。林小姐没有回头，随手关上百叶帘。办公室里安静得有些出奇。"
               "他脱下大衣挂在门口衣架上。她说今天先不谈了。他点点头，坐到了工位旁边。"
               "外面的风雪渐渐停了。")
        f1, _ = check(sents, new)
        assert not f1, f1
        f2, _ = check(sents, "他推开门。她站在窗边。")
        assert f2, "故障注入未报错"
        # 正向断言故障注入：句长对齐但零具名细节的抽象稿
        abstract = ("他心里有些复杂，走了进去。她站在那里，没有说话。外面的天气一直不好。"
                    "他轻声叫了她一下。她没有回答，只是安静地站在那里。屋里的气氛有些尴尬。"
                    "他把东西放在一边，没有再动。她说今天不想谈了。他点了点头，安静地坐在那里。"
                    "外面的声音渐渐小了。")
        f3, _ = check(sents, abstract)
        assert any("具体细节缺失" in x for x in f3), f3
        # 反向断言故障注入：口语堆砌但零具名细节
        colloquial = ("他那个，说实在的。就是，怎么说呢。总之那时候吧。反正就那样。然后她呢。"
                      "也那样的。他后来啊。就没再说了。她也是。算了。")
        f4, _ = check(sents, colloquial)
        assert any("具体细节缺失" in x for x in f4), f4
        # 反向断言故障注入：清单式堆砌具体词
        pile = "门窗桌椅杯碗摆满桌。" * 10
        f5, _ = check(sents, pile)
        assert any("具体词堆砌" in x for x in f5), f5
        # 序号污染：原句无序号，新句句首多出阿拉伯数字序号
        polluted = ("1她推开办公室的门。她背对众人守在前台。外面的雪下个不停。"
                    "他喊了一声她的昵称。她没有回头，随手关上百叶帘。办公室里安静得有些出奇。"
                    "他脱下大衣挂在门口衣架上。她说今天先不谈了。他点点头，坐到了工位旁边。"
                    "外面的风雪渐渐停了。")
        f6, _ = check(sents, polluted)
        assert any("句首章节序号污染" in x for x in f6), f6
        # 中文数词与小数金额不得误判（三日后 / 一具身子 / 九块九 / 七尺男儿）
        legit = ("三日后他推开办公室的门。她背对众人守在前台。外面的雪下个不停。"
                 "他喊了一声她的昵称。她没有回头，随手关上百叶帘。办公室里安静得有些出奇。"
                 "他脱下大衣挂在门口衣架上。她说今天先不谈了。他点点头，坐到了工位旁边。"
                 "二人走出楼门，风雪渐渐停了。")
        f7, _ = check(sents, legit)
        assert not any("序号污染" in x for x in f7), f7
        money = ("九块九一盒的饺子端上桌。她背对众人守在前台。外面的雪下个不停。"
                 "他喊了一声她的昵称。她没有回头，随手关上百叶帘。办公室里安静得有些出奇。"
                 "他脱下大衣挂在门口衣架上。她说今天先不谈了。他点点头，坐到了工位旁边。"
                 "外面的风雪渐渐停了。")
        f8, _ = check(sents, money)
        assert not any("序号污染" in x for x in f8), f8
        print("SELFTEST PASS"); return 0
    if len(sys.argv) < 3:
        print("用法: python gate_stage3.py <句槽.json> <正文片段.txt> [--start A --end B] [--no-chain] | --selftest"); return 2
    sents = json.load(open(sys.argv[1], encoding="utf-8"))["sentences"]
    new_text = open(sys.argv[2], encoding="utf-8").read()
    if "--start" in sys.argv:
        a = int(sys.argv[sys.argv.index("--start") + 1])
        b = int(sys.argv[sys.argv.index("--end") + 1])
        sents = sents[a - 1:b]
    fails, warns = check(sents, new_text)
    chain = []
    if "--no-chain" not in sys.argv:
        book_dir = os.path.dirname(os.path.abspath(sys.argv[1]))
        for step, name in (("第0步 切句", "句槽.json"), ("第2步 G2 剧情", "剧情圣经.md")):
            ok, msg = verify(book_dir, step, os.path.join(book_dir, name))
            if not ok:
                chain.append(msg)
        m = re.search(r"正文_第(\d+)部分", os.path.basename(sys.argv[2]))
        if m:
            from continuity_ledger import check as ledger_check, has_ledger
            seg = int(m.group(1))
            if not has_ledger(book_dir):
                # 豁免项：存量书（续写账本.json 从未生成）不做账本校验；新书按 SKILL 第3步须先 init
                warns.append("存量书无续写账本，账本判据豁免（新书须先 init 并逐段 commit）")
            elif ledger_check(book_dir, seg, quiet=True) != 0:
                chain.append("续写账本未提交前一段（第%d段前需 commit 第%d段）" % (seg, seg - 1))
    for w in warns: print("WARN", w)
    for f in fails + chain: print("FAIL", f)
    if fails or chain:
        print("G3 FAIL 共%d项" % (len(fails) + len(chain))); return 1
    seg = ""
    if "--start" in sys.argv:
        seg = "句%d-%d" % (a, b)
    log(os.path.dirname(os.path.abspath(sys.argv[1])), "第3步 G3 正文", "gate_stage3.py",
        sys.argv[2], "PASS(%dWARN)" % len(warns) if warns else "PASS", seg or "-")
    print("G3 PASS%s" % ("（%d条WARN）" % len(warns) if warns else "")); return 0

if __name__ == "__main__":
    sys.exit(main())
