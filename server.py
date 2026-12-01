#!/usr/bin/env python3
"""MD 速贴 — Tailscale 内网 Markdown 多文档粘贴/阅读服务

页面: GET /

API:
  GET    /api/health       → {"ok":true}
  GET    /api/docs         → {"docs":[{id,title,createdAt,updatedAt,size,preview},...]}  按 updatedAt 倒序
  POST   /api/docs         → 新建。body: JSON {"content":"...","title":"可选"} 或 text/plain 纯文本
                             → {"ok":true,"doc":{...},"url":"https://…/#/d/<id>"}
  GET    /api/docs/{id}    → {"id","title","content","createdAt","updatedAt"}
  PUT    /api/docs/{id}    → 更新, body 同 POST;返回 {"ok":true,"doc":{...}}
  DELETE /api/docs/{id}    → {"ok":true}

仅绑定 127.0.0.1,由 tailscale serve 安全代理到 tailnet;只有 tailnet 内设备可访问。
"""
import json
import os
import re
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(BASE, 'index.html')
DATA = os.path.join(BASE, 'data')
DOCS = os.path.join(DATA, 'docs')
OLD_DOC = os.path.join(DATA, 'doc.md')
MAX_BODY = 20 * 1024 * 1024
ID_RE = re.compile(r'[A-Za-z0-9_-]{1,64}')


def now():
    return time.time()


def doc_path(did):
    if not ID_RE.fullmatch(did):
        raise ValueError('bad id')
    return os.path.join(DOCS, did + '.json')


def new_id():
    for _ in range(5):
        did = secrets.token_hex(4)
        if not os.path.exists(doc_path(did)):
            return did
    raise RuntimeError('cannot allocate id')


def strip_inline(s):
    """去掉标题里的行内标记（==高亮==、**粗体**、*斜体*、`代码`、~~删除线~~、链接），只留纯文字。
    单个 * / _ 仅在词边界成对时才去掉，避免误伤 2*3*4、some_var_name。"""
    s = s.replace('==', '').replace('~~', '').replace('`', '')
    s = re.sub(r'\*\*(.+?)\*\*', r'\1', s)
    s = re.sub(r'__(.+?)__', r'\1', s)
    s = re.sub(r'(^|[\s(（])\*([^*\s]|[^*\s][^*]*?[^*\s])\*(?=$|[\s)），。,.!！?？:：;；])', r'\1\2', s)
    s = re.sub(r'(^|[\s(（])_([^_\s]|[^_\s][^_]*?[^_\s])_(?=$|[\s)），。,.!！?？:：;；])', r'\1\2', s)
    s = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', s)
    return ' '.join(s.split())


def derive_title(content, title=None):
    if title and title.strip():
        return strip_inline(title)[:60]
    for line in (content or '').splitlines():
        s = line.strip()
        if not s:
            continue
        s = s.lstrip('#').strip() if s.startswith('#') else s.lstrip('>+-*# ').strip()
        t = strip_inline(s)
        if t:
            return t[:60]
    return '无标题文档'


def preview_of(content):
    s = (content or '')[:600]
    i = s.rfind('\n')
    if i > 160:
        s = s[:i]
    if s.count('```') % 2:
        s += '\n```'
    return s


def load_doc(did):
    with open(doc_path(did), encoding='utf-8') as f:
        return json.load(f)


def save_doc(obj):
    os.makedirs(DOCS, exist_ok=True)
    p = doc_path(obj['id'])
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def list_docs():
    out = []
    try:
        names = os.listdir(DOCS)
    except OSError:
        names = []
    for n in names:
        if not n.endswith('.json'):
            continue
        try:
            d = load_doc(n[:-5])
            out.append({
                'id': d['id'],
                'title': d.get('title', ''),
                'createdAt': d.get('createdAt'),
                'updatedAt': d.get('updatedAt'),
                'size': len(d.get('content', '')),
                'preview': preview_of(d.get('content', '')),
            })
        except (OSError, ValueError, KeyError):
            continue
    out.sort(key=lambda x: x.get('updatedAt') or 0, reverse=True)
    return out


def migrate_old():
    """把 v1 的单文件 doc.md 迁移成一篇文档(只执行一次)"""
    if os.path.exists(OLD_DOC):
        try:
            with open(OLD_DOC, encoding='utf-8') as f:
                content = f.read()
            if content.strip():
                t = now()
                save_doc({'id': new_id(), 'title': derive_title(content),
                          'content': content, 'createdAt': t, 'updatedAt': t})
            os.replace(OLD_DOC, OLD_DOC + '.imported')
        except OSError:
            pass


class Handler(BaseHTTPRequestHandler):
    server_version = 'MDPad/2.0'

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _body_text(self):
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            length = 0
        if length > MAX_BODY:
            raise ValueError('payload too large')
        return self.rfile.read(length).decode('utf-8') if length else ''

    def _parse_content(self, raw):
        """JSON {"content","title"} 或纯文本"""
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return str(data.get('content', '')), data.get('title')
        except ValueError:
            pass
        return raw, None

    def _doc_id(self):
        part = self.path.split('?')[0].split('/')
        return part[3] if len(part) > 3 else ''

    def do_GET(self):
        path = self.path.split('?')[0]
        if path in ('/', '/index.html'):
            try:
                with open(INDEX, 'rb') as f:
                    page = f.read()
            except OSError:
                return self._send(500, '{"error":"index.html missing"}')
            return self._send(200, page, 'text/html; charset=utf-8')
        if path == '/api/health':
            return self._send(200, '{"ok":true}')
        if path == '/api/docs':
            return self._send(200, json.dumps({'docs': list_docs()}, ensure_ascii=False))
        if path.startswith('/api/docs/'):
            try:
                d = load_doc(self._doc_id())
            except (OSError, ValueError):
                return self._send(404, '{"error":"not found"}')
            return self._send(200, json.dumps(d, ensure_ascii=False))
        return self._send(404, '{"error":"not found"}')

    def do_POST(self):
        if self.path.split('?')[0] != '/api/docs':
            return self._send(404, '{"error":"not found"}')
        try:
            raw = self._body_text()
        except ValueError:
            return self._send(413, '{"error":"payload too large"}')
        content, title = self._parse_content(raw)
        t = now()
        doc = {'id': new_id(), 'title': derive_title(content, title),
               'content': content, 'createdAt': t, 'updatedAt': t}
        save_doc(doc)
        host = self.headers.get('Host', '')
        url = ('https://' + host + '/#/d/' + doc['id']) if host else ''
        return self._send(200, json.dumps(
            {'ok': True, 'doc': doc, 'url': url}, ensure_ascii=False))

    def do_PUT(self):
        if not self.path.split('?')[0].startswith('/api/docs/'):
            return self._send(404, '{"error":"not found"}')
        try:
            d = load_doc(self._doc_id())
        except (OSError, ValueError):
            return self._send(404, '{"error":"not found"}')
        try:
            raw = self._body_text()
        except ValueError:
            return self._send(413, '{"error":"payload too large"}')
        content, title = self._parse_content(raw)
        d['content'] = content
        d['title'] = derive_title(content, title)
        d['updatedAt'] = now()
        save_doc(d)
        return self._send(200, json.dumps({'ok': True, 'doc': d}, ensure_ascii=False))

    def do_DELETE(self):
        if not self.path.split('?')[0].startswith('/api/docs/'):
            return self._send(404, '{"error":"not found"}')
        try:
            os.remove(doc_path(self._doc_id()))
        except (OSError, ValueError):
            pass
        return self._send(200, '{"ok":true}')

    def log_message(self, fmt, *args):
        pass


if __name__ == '__main__':
    os.makedirs(DOCS, exist_ok=True)
    migrate_old()
    srv = ThreadingHTTPServer(('127.0.0.1', 8321), Handler)
    print('md-pad server (multi-doc) on http://127.0.0.1:8321', flush=True)
    srv.serve_forever()
