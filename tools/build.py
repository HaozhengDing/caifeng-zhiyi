"""Build a browsable Markdown catalogue. Python 3.9+, no network or dependencies."""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
OUT = {}


def require(test, message):
    if not test:
        raise ValueError(message)


def read(name):
    return json.loads((ROOT / 'data' / name).read_text(encoding='utf-8'))


def save(path, text):
    OUT[path] = text.strip() + '\n'


sources = read('sources.json')
topics = read('topics.json')
cards = {}
batches = {}
for p in sorted((ROOT / 'data' / 'records').glob('*.json')):
    for r in read('records/' + p.name):
        key = r['id']
        require(re.fullmatch('[A-Z][0-9]+', key) and key not in cards, key)
        cards[key] = r
        batches[key] = p.stem

groups = ['地方', '文本', '文献', '方法', '复核']
scores = ['奇幻', '认知', '人情', '声画']
back = defaultdict(set)
edges = defaultdict(list)
used = defaultdict(list)
for sid, src in sources.items():
    uri = urlsplit(src['url'])
    require(uri.scheme == 'https' and uri.hostname and not uri.fragment, sid)
require(len(set(s['url'] for s in sources.values())) == len(sources), 'duplicate URL')
for k, r in cards.items():
    require(all(r[f].strip() for f in ('title', 'style', 'cite', 'what', 'limit', 'era', 'place')), k)
    require(r['group'] in groups and r['tags'] and len(set(r['tags'])) == len(r['tags']), k)
    require(type(r['confidence']) is int and 1 <= r['confidence'] <= 5, k)
    if 'reading' in r:
        require(r['group'] == '文本' and set(r['reading']) == set(scores), k)
        require(all(type(v) is int and 0 <= v <= 5 for v in r['reading'].values()), k)
    if r['group'] == '复核':
        require(len(set(r['related'])) >= 2 and not r.get('refs'), k)
    else:
        require(r.get('refs'), k)
    for ref in r.get('refs', []):
        sid = ref.partition('#')[0]
        require(sid in sources, ref)
        used[sid].append(k)
    for to in r['related']:
        require(to in cards and to != k, (k, to))
        back[to].add(k)
require(set(used) == set(sources), 'unused source')
for a, b, kind, note in read('relations.json'):
    require(a in cards and b in cards and a != b and kind and note, [a, b])
    edges[a].append((b, kind, note))
    edges[b].append((a, kind, note))
for slug, (title, members) in topics.items():
    require(set(members.split()) <= cards.keys(), slug)
    page = (ROOT / 'topics' / (slug + '.md')).read_text(encoding='utf-8')
    require(all('/' + k + '.md)' in page for k in members.split()), slug)


def ref(k):
    return f"[{k}　{cards[k]['title']}](../cards/{k}.md)"


def link(s):
    sid, mark, page = s.partition('#')
    src = sources[sid]
    suffix = ""
    if re.fullmatch(r"page=[0-9]+", page):
        uri = urlsplit(src['url'])
        if uri.hostname == 'commons.wikimedia.org' and uri.path.lower().endswith('.djvu'):
            mark = '&' if uri.query else '?'
            suffix = f" · DjVu {page[5:]}"
        else:
            suffix = f" · PDF {page[5:]}"
    return f"[{sid} · {src['name']}{suffix}]({src['url']}{mark}{page})"


def row(values):
    return '| ' + ' | '.join(str(x).replace('|', '／') for x in values) + ' |'


def table(cols, lines):
    return '\n'.join([row(cols), row(['---'] * len(cols)), *(row(l) for l in lines)])


def related(k):
    r = cards[k]
    featured = {a for a, *_ in edges[k]}
    parts = [f'- {kind}　{ref(to)}。{note}' for to, kind, note in edges[k]]
    if r['group'] == '复核':
        parts.extend(f'- 复核依据　{ref(to)}' for to in r['related'])
        featured.update(r['related'])
    other = set(r['related']).union(back[k]) - featured
    if other:
        parts.append('- 延伸阅读　' + '　·　'.join(ref(x) for x in sorted(other)))
    for slug, (title, members) in topics.items():
        if k in members.split():
            parts.append(f'- 专题　[{title}](../topics/{slug}.md)')
    return '\n'.join(parts)


def heading(title):
    return f'# {title}\n\n[采风志异](../README.md)　·　[目录](../index/README.md)　·　[读分与核证](../docs/criteria.md)\n\n'


for k, r in cards.items():
    text = heading(k + '　' + r['title'])
    text += ' · '.join([r[f] for f in ('group', 'style', 'era', 'place')]) + '\n\n'
    text += '　'.join('〔' + t + '〕' for t in r['tags']) + '\n\n'
    text += ('## 复核结果' if r['group'] == '复核' else '## 记载') + '\n\n' + r['what'] + '\n\n'
    text += f"**证据边界**　{r['limit']}\n\n## 回查\n\n{r['cite']}\n\n"
    if r.get('refs'):
        text += '　·　'.join(link(s) for s in r['refs']) + '\n\n'
    text += f"**可信度 {r['confidence']}/5**　"
    text += ('评标题中的肯定说法。' if r['group'] == '复核' else '只评上面这条记载能否回查。')
    if 'reading' in r:
        text += '\n\n编者试读　' + '　'.join(f"{n} {r['reading'][n]}" for n in scores)
    text += '\n\n## 参看\n\n' + related(k)
    text += f"\n\n---\n\n[查看编目数据](../data/records/{batches[k]}.json) · [查阅批次](../docs/rounds.md)"
    save('cards/' + k + '.md', text)

dimensions = {
    'place': ('地域与叙事地', '地点是检索线索。文学里的地点、人物籍贯、申报地区与采录地分别读。'),
    'era': ('时代', '按所读文本或记录编目。编纂、讲述和事件可能相隔数百年。'),
    'style': ('体裁与材料类型', '同一母题可能出现于多种体裁。'),
    'tags': ('主题与母题', '关键词用于发现邻近材料。共享标签不表示同源。'),
    'group': ('分部总目', '文本部分另有主观试读分。复核问题单列，不计入资料总数。'),
    'confidence': ('可信度', '由高到低。5 分可以只说明文本经过核对。复核问题另列。')
}
era_order = '先秦 先秦两汉 西汉 东汉 六朝 西晋 东晋 唐 五代 宋代辑本 北宋 两宋之际 南宋 元 元末明初 明 清 17世纪 19世纪 现代 当代 译本'.split()
intro = heading('目录') + '\n'.join(f'- [{n}]({key}.md)　{desc}' for key, (n, desc) in dimensions.items())
intro += '\n- [阅读分项](reading.md)　按奇幻、认知、人情和声画的任一维度查找文本。'
intro += '\n- [出处反查](sources.md)　同一网页或书影指向哪些记录？'
intro += '\n\n## 对读专题\n\n' + '\n'.join(f'- [{t}](../topics/{s}.md)' for s, (t, _) in topics.items())
save('index/README.md', intro)
for dim, (label, desc) in dimensions.items():
    buckets = defaultdict(list)
    for k, r in cards.items():
        if dim != 'group' and r['group'] == '复核':
            continue
        keys = r[dim] if dim == 'tags' else [r[dim]]
        for name in keys:
            if dim == 'place':
                name = name.split('·')[0]
            buckets[name].append(k)
    names = sorted(buckets, reverse=dim == 'confidence')
    if dim == 'group':
        names = sorted(buckets, key=groups.index)
    if dim == 'era':
        names = sorted(buckets, key=era_order.index)
    text = heading(label) + desc + '\n\n'
    text += '　'.join(f'[{name}](#s{i})' for i, name in enumerate(names)) + '\n'
    for i, name in enumerate(names):
        keys = buckets[name]
        text += f'\n<a id="s{i}"></a>\n\n## {name}　{len(keys)} 条\n\n'
        fields = {'place': '地点线索', 'era': '时代', 'style': '体裁', 'confidence': '可信'}
        if dim in fields and dim != 'place':
            del fields[dim]
        text += table(['记录', *fields.values()], ([ref(k), *(cards[k][f] for f in fields)] for k in keys)) + '\n'
    save('index/' + dim + '.md', text)

text = heading('阅读分项') + '仅限已评文本，分项之间不求和。数字为编辑判断。'
for n in scores:
    text += '\n\n## ' + n + '\n\n'
    for v in reversed(range(6)):
        refs = [ref(k) for k, r in cards.items() if r.get('reading', {}).get(n) == v]
        if refs:
            text += f"- **{v} 分**　" + '　·　'.join(refs) + '\n'
save('index/reading.md', text)
text = heading('出处反查') + '同一文献的多个载体可各有入口。一项入口只登记一次。页码在记录卡中。\n\n'
text += table(['来源入口', '站点', '记录'], ([link(k), urlsplit(s['url']).hostname,
    '　'.join(ref(c) for c in dict.fromkeys(used[k]))] for k, s in sources.items()))
save('index/sources.md', text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='check generated pages and links without writing')
    check = parser.parse_args().check
    for path, value in OUT.items():
        p = ROOT / path
        if check:
            require(p.exists() and p.read_text(encoding='utf-8') == value, 'stale page ' + path)
        else:
            p.parent.mkdir(exist_ok=True)
            with p.open('w', encoding='utf-8', newline='\n') as fh:
                fh.write(value)
    for folder in ['index', 'cards']:
        for p in (ROOT / folder).glob('*.md'):
            require(p.relative_to(ROOT).as_posix() in OUT, 'orphan page ' + str(p))
    # Resolve each relative path once per parent directory in this run.
    checked_links = set()
    for p in [ROOT / 'README.md', *(p for d in ['index', 'cards', 'docs', 'topics'] for p in (ROOT/d).glob('*.md'))]:
        content = p.read_text(encoding='utf-8')
        # The tag catalogue has thousands of section links. Scan its anchors once.
        markers = set(re.findall(r'id="([^"]+)"', content))
        for dest in re.findall(r'\]\(([^)]+)\)', content):
            if dest.startswith('https://'):
                continue
            if dest.startswith('#'):
                require(dest[1:] in markers, (p, dest))
                continue
            key = (p.parent, dest)
            if key in checked_links:
                continue
            target = (p.parent / dest).resolve()
            require(target.is_relative_to(ROOT) and target.is_file(), (p, dest))
            checked_links.add(key)
    count = sum(r['group'] == '复核' for r in cards.values())
    print(f'{len(cards)-count} records, {count} checks, {len(sources)} URLs, {len(OUT)} generated pages')


if __name__ == '__main__':
    main()
