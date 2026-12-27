# -*- coding: utf-8 -*-
"""yanxuan.org 自动原文抓取器（确定性脚本，任何大模型直接运行即可，不依赖模型能力）。

用法（在项目根目录执行）:
    python fetch_yanxuan.py [数量]     # 数量默认 2

行为:
    1. 拉取 https://www.yanxuan.org 首页，按推荐序列出作品（站点无服务端浏览量数据，
       "浏览量前N" 以此口径实现，见脚本输出中的 ranking_note）
    2. 读取 抓取/抓取清单.json，跳过已抓取过的标题与 URL（去重不重抓）
    3. 抓取详情页，解码 compressed-story 标签内 base64+zlib 压缩流为全文
    4. 存到 抓取/<书名>/原文.txt（含标题/来源/日期头部），并登记 抓取/抓取清单.json

退出码:
    0  成功（含"无新作品"或"无新作品可抓"的正常情况）
    1  网络失败 / 解码失败 / 目录不可写
"""
import base64
import html
import json
import os
import re
import sys
import urllib.request
import zlib
from datetime import date
from urllib.parse import unquote

BASE = 'https://www.yanxuan.org'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0'}
MANIFEST_REL = os.path.join('抓取', '抓取清单.json')
RANKING_NOTE = '站点无服务端浏览量数据，以首页推荐序为排序口径'


def http_get(url, retries=1):
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read().decode('utf-8', 'ignore')
        except Exception:
            if i == retries:
                raise
    return ''


def home_items():
    """首页推荐序作品列表: [(标题, 作者, url), ...]"""
    c = http_get(BASE + '/')
    seen, items = set(), []
    for u, t in re.findall(r'href="(/yanxuan/[^"]+)"[^>]*>([^<]{2,40})</a>', c):
        t = html.unescape(t).strip()
        if t in ('阅读全文', '»') or u in seen:
            continue
        seen.add(u)
        # /yanxuan/<字母>/<作者>/<书名>/  -> 按非空段取 [3] 为作者
        parts = [p for p in u.split('/') if p]
        author = unquote(parts[3]) if len(parts) > 3 else ''
        items.append((t, author, BASE + u))
    return items


def fetch_fulltext(url):
    """解码详情页正文。返回 (标题, 纯文本正文)。"""
    c = http_get(url)
    tm = re.search(r'<title>([^<]*)', c)
    title = html.unescape(tm.group(1)).strip() if tm else url
    title = re.sub(r'\s*\|\s*盐选\s*$', '', title).strip()
    m = re.search(r'id="compressed-story">([A-Za-z0-9+/=]+)<', c)
    if m:
        raw = base64.b64decode(m.group(1))
        body = None
        for wbits in (15, -15, 47):
            try:
                body = zlib.decompress(raw, wbits).decode('utf-8', 'ignore')
                break
            except Exception:
                continue
        if body is None:
            raise RuntimeError('compressed-story 解码失败（zlib 各 wbits 均失败）')
    else:
        # 兜底：部分页面正文在明文区
        m2 = re.search(r'<div class="content[^"]*"[^>]*>(.*)', c, re.S)
        body = m2.group(1) if m2 else c
        raise_if_placeholder(body)
    body = re.sub(r'<br\s*/?>', '\n', body)
    body = re.sub(r'</p>', '\n', body)
    body = re.sub(r'<[^>]+>', '', body)
    body = html.unescape(body)
    lines = [l.strip() for l in body.split('\n') if l.strip()]
    return title, '\n'.join(lines)


def raise_if_placeholder(body):
    if 'compressed-story' not in body and len(body) < 200:
        raise RuntimeError('页面无可解码正文（可能为占位页或正文被移除）')


def safe_name(title):
    return re.sub(r'[\\/:*?"<>|]', '_', title).strip() or '未命名'


def load_manifest():
    if os.path.exists(MANIFEST_REL):
        with open(MANIFEST_REL, encoding='utf-8') as f:
            return json.load(f)
    return {'source': BASE, 'ranking_note': RANKING_NOTE, 'items': []}


def main():
    n = 2
    if len(sys.argv) > 1:
        try:
            n = int(sys.argv[1])
        except ValueError:
            print('数量参数必须是整数: ' + sys.argv[1])
            sys.exit(1)

    manifest = load_manifest()
    fetched_titles = {it['title'] for it in manifest['items']}
    fetched_urls = {it['url'] for it in manifest['items']}

    new_items = []
    for t, author, url in home_items():
        if t in fetched_titles or url in fetched_urls:
            continue
        new_items.append((t, author, url))
        if len(new_items) == n:
            break

    if not new_items:
        print(json.dumps({'fetched': [], 'note': '首页前 %d 部均已抓取，无新作品' % n},
                         ensure_ascii=False))
        return 0

    os.makedirs('抓取', exist_ok=True)
    results = []
    for title, author, url in new_items:
        try:
            real_title, body = fetch_fulltext(url)
            folder = os.path.join('抓取', safe_name(real_title))
            os.makedirs(folder, exist_ok=True)
            out_rel = os.path.join('抓取', safe_name(real_title), '原文.txt')
            meta_rel = os.path.join('抓取', safe_name(real_title), '原文_meta.json')
            meta = {
                'title': real_title,
                'author': author or '未知',
                'url': url,
                'fetched_at': date.today().isoformat(),
            }
            # 元信息单独落盘，原文.txt 只存纯正文，杜绝头部混入句槽
            with open(meta_rel, 'w', encoding='utf-8') as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
            with open(out_rel, 'w', encoding='utf-8') as f:
                f.write(body + '\n')
            manifest['items'].append({
                'title': real_title,
                'author': author or '未知',
                'url': url,
                'chars': len(body),
                'fetched_at': date.today().isoformat(),
                'folder': out_rel,
            })
            results.append({'title': real_title, 'chars': len(body), 'file': out_rel})
        except Exception as e:
            print('抓取失败: %s -> %s' % (url, e), file=sys.stderr)
            results.append({'title': title, 'error': str(e), 'url': url})

    manifest['ranking_note'] = RANKING_NOTE
    with open(MANIFEST_REL, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    ok = [r for r in results if 'error' not in r]
    print(json.dumps({'fetched': ok,
                      'ranking_note': RANKING_NOTE,
                      'manifest': MANIFEST_REL},
                     ensure_ascii=False, indent=2))
    if not ok:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
