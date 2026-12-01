#!/usr/bin/env python3
"""组装 MD 速贴单文件页面。

src/template.html + src/vendor/*(渲染库与样式) + src/icons/*(lucide 图标) + 自绘字标
→ index.html(服务器提供) 与 ../md-pad.html(可离线双击的同一份文件)

用法: python3 ~/md-pad/assemble.py
改完 template.html 后重跑即可,服务端无需重启(每次请求都重新读取 index.html)。
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'src'

# 页面里不允许出现的符号:emoji、箭头、带圈数字、杂项符号等(⌘ 作为快捷键符号放行)
FORBIDDEN = re.compile(
    '[\U0001F000-\U0001FAFF\u2190-\u22FF\u2300-\u23FF\u2460-\u27BF\u2B00-\u2BFF\uFE0F\u200D]')
ALLOWED = {'\u2318'}  # ⌘


def read(path):
    return path.read_text(encoding='utf-8')


def inline_js(path):
    # 防止内嵌 JS 里的 </script 提前闭合标签('\/' 在 JS 字符串/正则中等价于 '/')
    return read(path).replace('</script', '<\\/script')


def inline_css(path):
    s = read(path)
    assert '</style' not in s, path
    return s


def build_sprite(icons_dir):
    icons = {}
    for p in sorted(icons_dir.glob('*.svg')):
        s = read(p)
        inner = re.sub(r'^.*?<svg[^>]*>', '', s, count=1, flags=re.S).rsplit('</svg>', 1)[0].strip()
        icons[p.stem] = ' '.join(inner.split())
    # 自绘字标(lucide 已移除品牌图标)
    icons['mark'] = ('<text x="12" y="17.6" text-anchor="middle" font-size="15" font-weight="700" '
                     'fill="currentColor" stroke="none">M</text>')
    return icons


def main():
    tpl = read(SRC / 'template.html')
    icons = build_sprite(SRC / 'icons')

    required = set(re.findall(r'#i-([a-z0-9-]+)', tpl))
    required |= set(re.findall(r"icon\('([a-z0-9-]+)'", tpl))
    missing = required - set(icons)
    assert not missing, '缺少图标: %s' % sorted(missing)

    sprite = ('<svg xmlns="http://www.w3.org/2000/svg" style="display:none" aria-hidden="true">'
              + ''.join('<symbol id="i-%s" viewBox="0 0 24 24">%s</symbol>' % (n, icons[n])
                        for n in sorted(icons))
              + '</svg>')

    v = SRC / 'vendor'
    subs = {
        '__GMD_LIGHT__':   inline_css(v / 'gmd-light.css'),
        '__GMD_DARK__':    inline_css(v / 'gmd-dark.css'),
        '__HLJS_LIGHT__':  inline_css(v / 'hljs-github.css'),
        '__HLJS_DARK__':   inline_css(v / 'hljs-github-dark.css'),
        '__MARKED_JS__':   inline_js(v / 'marked.min.js'),
        '__HLJS_JS__':     inline_js(v / 'hljs.min.js'),
        '__ICON_SPRITE__': sprite,
    }
    for token, content in subs.items():
        assert tpl.count(token) == 1, '占位符 %s 应恰好出现一次,实际 %d' % (token, tpl.count(token))
        tpl = tpl.replace(token, content)
    # 占位符在模板里独占一行;库代码中可能有 __X__ 形式的标识符,所以只匹配整行
    assert not re.search(r'^__[A-Z_]+__\s*$', tpl, re.M), '仍有未替换的占位符'
    assert tpl.count('<symbol ') == len(icons)

    bad = sorted({'U+%04X %s' % (ord(c), c) for c in FORBIDDEN.findall(tpl) if c not in ALLOWED})
    assert not bad, '页面里残留 emoji/符号: %s' % bad

    js = tpl[tpl.rfind('<script>'):]
    names = sorted(set(re.findall(r'id="(btn-[a-z-]+)"', tpl)))
    unwired = [n for n in names if ("'" + n + "'") not in js]
    assert not unwired, '这些按钮没有绑定事件: %s' % unwired

    served = ROOT / 'index.html'
    served.write_text(tpl, encoding='utf-8')
    standalone = ROOT.parent / 'md-pad.html'
    standalone.write_text(tpl, encoding='utf-8')

    print('OK %d bytes | icons %d | buttons %d | %s' % (
        len(tpl.encode()), len(icons), len(names), served))
    print('   同步写入 %s' % standalone)


if __name__ == '__main__':
    try:
        main()
    except AssertionError as e:
        sys.exit('组装失败: %s' % e)
