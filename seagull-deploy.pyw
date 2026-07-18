# -*- coding: utf-8 -*-
"""
海鸥部署 - Cloudflare Pages 一键部署客户端
拖拽 HTML/图片 → Base64 内嵌 → 部署上线
双击这个文件就能用
"""

import os
import sys
import re
import shutil
import base64
import mimetypes
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "tkinterdnd2"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    from tkinterdnd2 import TkinterDnD, DND_FILES

SITES_ROOT = os.path.join(os.path.expanduser("~"), "Desktop", "sites")
IMG_EXTS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.ico', '.bmp'}

# pythonw 不继承完整 PATH，用绝对路径
NPX = shutil.which("npx.cmd") or shutil.which("npx") or r"C:\Program Files\nodejs\npx.cmd"

MIME_EXTRA = {
    ".svg": "image/svg+xml", ".webp": "image/webp", ".ico": "image/x-icon",
    ".bmp": "image/bmp", ".tiff": "image/tiff", ".tif": "image/tiff",
    ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf",
    ".otf": "font/otf", ".mp3": "audio/mpeg", ".mp4": "video/mp4",
    ".webm": "video/webm", ".wav": "audio/wav", ".ogg": "audio/ogg",
}


def file_to_data_uri(file_path):
    if not file_path or file_path.startswith("data:") or file_path.startswith("http"):
        return None
    clean = file_path.split("?")[0].split("#")[0]
    if clean.startswith("file://"):
        clean = clean[7:]
    if not os.path.isabs(clean):
        return None
    if not os.path.isfile(clean):
        return None
    mime, _ = mimetypes.guess_type(clean)
    if not mime:
        mime = MIME_EXTRA.get(os.path.splitext(clean)[1].lower(), "application/octet-stream")
    try:
        with open(clean, "rb") as f:
            data = f.read()
        return "data:{};base64,{}".format(mime, base64.b64encode(data).decode("ascii"))
    except Exception:
        return None


def resolve_local(path, src_dir):
    p = path.split("?")[0].split("#")[0]
    if p.startswith("file://"):
        p = p[7:]
    if not os.path.isabs(p):
        p = os.path.normpath(os.path.join(src_dir, p))
    return p


def inline_assets(html_path, log_cb=None):
    def log(msg):
        if log_cb:
            log_cb("log", msg)

    with open(html_path, "r", encoding="utf-8", errors="replace") as f:
        html = f.read()

    src_dir = os.path.dirname(os.path.abspath(html_path))
    count = 0

    def make_replacer(tag):
        def replacer(m):
            nonlocal count
            full = m.group(0)
            val = m.group(1)
            resolved = resolve_local(val, src_dir)
            uri = file_to_data_uri(resolved)
            if uri:
                count += 1
                return full.replace(val, uri)
            return full
        return replacer

    html = re.sub(r'<img\b[^>]*\bsrc="([^"]*)"', make_replacer("src"), html, flags=re.I)
    html = re.sub(r"<img\b[^>]*\bsrc='([^']*)'", make_replacer("src"), html, flags=re.I)
    html = re.sub(r'<link\b[^>]*\bhref="([^"]*)"', make_replacer("href"), html, flags=re.I)
    html = re.sub(r"<link\b[^>]*\bhref='([^']*)'", make_replacer("href"), html, flags=re.I)
    html = re.sub(r'<script\b[^>]*\bsrc="([^"]*)"', make_replacer("src"), html, flags=re.I)
    html = re.sub(r"<script\b[^>]*\bsrc='([^']*)'", make_replacer("src"), html, flags=re.I)

    for pat in [
        r'<source\b[^>]*\bsrc="([^"]*)"',
        r'<audio\b[^>]*\bsrc="([^"]*)"',
        r'<video\b[^>]*\bsrc="([^"]*)"',
        r'<video\b[^>]*\bposter="([^"]*)"',
    ]:
        html = re.sub(pat, make_replacer("src"), html, flags=re.I)

    html = re.sub(r'url\("([^"]*)"\)', make_replacer("url"), html, flags=re.I)
    html = re.sub(r"url\('([^']*)'\)", make_replacer("url"), html, flags=re.I)
    html = re.sub(r"url\(((?!data:|https?://)[^\"')\s]*)\)", make_replacer("url"), html, flags=re.I)

    if count:
        log(f"Base64 内嵌完成: {count} 个本地文件")

    return html


def wrap_image_as_html(img_path):
    uri = file_to_data_uri(img_path)
    if not uri:
        raise ValueError("无法编码图片: " + img_path)
    title = os.path.splitext(os.path.basename(img_path))[0]
    return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{0}</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:100%;height:100%;background:#0d1117;display:flex;align-items:center;justify-content:center;overflow:hidden}}
img{{max-width:100%;max-height:100%;object-fit:contain}}
</style>
</head>
<body><img src="{1}" alt="{0}"></body>
</html>'''.format(title, uri)


def get_wrangler_projects():
    try:
        r = subprocess.run(
            [NPX, "wrangler", "pages", "project", "list"],
            capture_output=True, text=True, encoding="utf-8", timeout=30
        )
        return [n.strip() for n in re.findall(r"│\s*([a-zA-Z0-9_-]+)\s*│", r.stdout) if n.strip()]
    except Exception:
        return []


def do_deploy(html_path, project_name, callback):
    def log(msg):
        callback("log", msg)
    def done(url=""):
        callback("done", url)

    try:
        proj_dir = os.path.join(SITES_ROOT, project_name)
        if os.path.exists(proj_dir):
            shutil.rmtree(proj_dir)
        Path(proj_dir).mkdir(parents=True, exist_ok=True)

        ext = os.path.splitext(html_path)[1].lower()
        if ext in IMG_EXTS:
            log("图片 -> 自动包装为 HTML")
            html_content = wrap_image_as_html(html_path)
        else:
            html_content = inline_assets(html_path, callback)

        index_path = os.path.join(proj_dir, "index.html")
        with open(index_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        log("准备就绪: 1 个文件 (所有资源已 Base64 内嵌)")

        existing = get_wrangler_projects()
        if project_name not in existing:
            log("创建项目: " + project_name)
            subprocess.run(
                [NPX, "wrangler", "pages", "project", "create", project_name,
                 "--production-branch", "main"],
                capture_output=True, text=True, encoding="utf-8", timeout=30
            )

        log("上传中...")
        r = subprocess.run(
            [NPX, "wrangler", "pages", "deploy", proj_dir,
             "--project-name", project_name, "--commit-dirty=true"],
            capture_output=True, text=True, encoding="utf-8", timeout=120
        )

        output = r.stdout + r.stderr
        for line in output.split("\n"):
            line = line.strip()
            if line:
                log(line)

        if r.returncode != 0:
            done("部署失败: " + r.stderr.strip())
            return

        m = re.search(r'https://[a-f0-9]+\.' + re.escape(project_name) + r'(?:-\w+)?\.pages\.dev', output)
        url = m.group(0) if m else "https://{}.pages.dev".format(project_name)
        done(url)

    except subprocess.TimeoutExpired:
        done("超时，检查网络")
    except Exception as e:
        done("错误: " + str(e))


class DeployApp:
    def __init__(self, root):
        self.root = root
        self.root.title("海鸥部署 - Cloudflare Pages")
        self.root.geometry("720x680")
        self.root.minsize(600, 600)
        self.root.configure(bg="#0d1117")

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#0d1117")
        style.configure("TLabel", background="#0d1117", foreground="#c9d1d9")
        style.configure("TButton", font=("Microsoft YaHei UI", 10), padding=8)
        style.configure("TEntry", font=("Microsoft YaHei UI", 11))

        self.html_path = None
        self.deploying = False
        self.build_ui()
        # 后台检查网络状态，不阻塞界面启动
        threading.Thread(target=self.check_status, daemon=True).start()

    def build_ui(self):
        hdr = tk.Frame(self.root, bg="#0d1117")
        hdr.pack(fill="x", pady=(24, 4))
        tk.Label(hdr, text="海鸥部署", font=("Microsoft YaHei UI", 24, "bold"),
                 fg="#58a6ff", bg="#0d1117").pack()
        tk.Label(hdr, text="拖拽 HTML/图片 -> Base64 -> 上线",
                 font=("Microsoft YaHei UI", 10), fg="#8b949e", bg="#0d1117").pack()

        self.drop_frame = tk.Frame(self.root, bg="#161b22", bd=0,
                                   highlightthickness=2, highlightbackground="#30363d",
                                   cursor="hand2")
        self.drop_frame.pack(fill="x", padx=40, pady=(16, 8), ipady=55)
        self.drop_label = tk.Label(self.drop_frame,
                                   text="HTML/图片拖到这\n点此选择文件",
                                   font=("Microsoft YaHei UI", 13), fg="#8b949e",
                                   bg="#161b22", justify="center")
        self.drop_label.pack(expand=True)

        self.drop_frame.bind("<Button-1>", self.pick_file)
        self.drop_label.bind("<Button-1>", self.pick_file)
        self.drop_frame.drop_target_register(DND_FILES)
        self.drop_frame.dnd_bind("<<Drop>>", self.on_drop)

        self.file_label = tk.Label(self.root, text="", fg="#3fb950", bg="#0d1117",
                                   font=("Microsoft YaHei UI", 9), wraplength=640)
        self.file_label.pack(fill="x", padx=40, pady=(0, 4))

        nf = ttk.Frame(self.root)
        nf.pack(fill="x", padx=40, pady=(4, 0))
        ttk.Label(nf, text="项目名称", font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w")
        self.name_var = tk.StringVar()
        self.name_entry = ttk.Entry(nf, textvariable=self.name_var, width=50)
        self.name_entry.pack(fill="x", pady=(4, 0))
        self.name_var.trace_add("write", self.on_name_change)
        self.name_hint = tk.Label(nf, text="", fg="#8b949e", bg="#0d1117",
                                  font=("Microsoft YaHei UI", 9))
        self.name_hint.pack(anchor="w")

        btn_frame = tk.Frame(self.root, bg="#0d1117")
        btn_frame.pack(pady=(16, 12))
        self.deploy_btn = tk.Button(btn_frame, text="部署上线",
                                    font=("Microsoft YaHei UI", 14, "bold"),
                                    fg="#fff", bg="#238636", relief="flat",
                                    cursor="hand2", padx=48, pady=10, bd=0,
                                    state="disabled", command=self.start_deploy)
        self.deploy_btn.pack()

        tk.Label(self.root, text="部署日志", font=("Microsoft YaHei UI", 11, "bold"),
                 fg="#c9d1d9", bg="#0d1117").pack(anchor="w", padx=40, pady=(0, 2))

        log_frame = tk.Frame(self.root, bg="#0d1117", highlightthickness=1,
                             highlightbackground="#30363d")
        log_frame.pack(fill="both", expand=True, padx=40, pady=(0, 24))

        self.log_text = tk.Text(log_frame, bg="#0d1117", fg="#8b949e",
                                insertbackground="#c9d1d9", font=("Consolas", 9),
                                relief="flat", bd=0, padx=12, pady=10,
                                wrap="word", state="disabled")
        self.log_text.pack(side="left", fill="both", expand=True)

        sb = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        sb.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=sb.set)

    def pick_file(self, event=None):
        path = filedialog.askopenfilename(
            title="选择 HTML 或图片文件",
            filetypes=[
                ("HTML", "*.html;*.htm"), ("图片", "*.png;*.jpg;*.jpeg;*.gif;*.webp;*.svg;*.ico;*.bmp"),
                ("所有", "*.*")
            ]
        )
        if path:
            self.set_file(path)

    def on_drop(self, event):
        data = event.data
        paths = []
        for m in re.finditer(r'\{([^{}]+)\}|(\S+)', data.strip()):
            p = (m.group(1) or m.group(2)).strip()
            if p and os.path.exists(p):
                paths.append(p)
        if not paths:
            messagebox.showwarning("别乱拖", "操，拖个 HTML 或图片文件进来！")
            return
        path = os.path.normpath(paths[0])
        ext = os.path.splitext(path)[1].lower()
        if ext in {'.html', '.htm'} or ext in IMG_EXTS:
            self.set_file(path)
        else:
            messagebox.showwarning("别乱拖", "不支持: " + ext)

    def set_file(self, path):
        self.html_path = path
        basename = os.path.basename(path)
        ext = os.path.splitext(path)[1].lower()
        tag = " (图片)" if ext in IMG_EXTS else ""
        self.file_label.config(text="已选择: " + basename + tag)
        self.drop_frame.configure(highlightbackground="#238636")
        self.drop_label.configure(text="ok\n" + basename, fg="#3fb950")
        name = re.sub(r'[^a-zA-Z0-9_-]', '-', os.path.splitext(basename)[0])
        name = name.strip('-').lower()[:40]
        if name:
            self.name_var.set(name)
        self.update_deploy_btn()

    def on_name_change(self, *args):
        name = self.name_var.get().strip()
        self.name_hint.config(
            text=("https://{}-xxx.pages.dev".format(name) if name else "")
        )
        self.update_deploy_btn()

    def update_deploy_btn(self):
        ok = bool(self.html_path and self.name_var.get().strip() and not self.deploying)
        self.deploy_btn.configure(state="normal" if ok else "disabled")

    def start_deploy(self):
        if self.deploying:
            return
        name = self.name_var.get().strip()
        if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9_-]{0,51}$', name):
            messagebox.showwarning("项目名不对",
                                   "只允许字母数字横杠下划线，3-52字符")
            return
        self.deploying = True
        self.deploy_btn.configure(text="部署中...", bg="#30363d", state="disabled")
        self.log("")
        self.log("开始部署: " + name)
        threading.Thread(target=do_deploy,
                         args=(self.html_path, name, self.deploy_callback),
                         daemon=True).start()

    def deploy_callback(self, event, data):
        self.root.after(0, lambda: self.handle_callback(event, data))

    def handle_callback(self, event, data):
        if event == "log":
            self.log(data)
        elif event == "done":
            self.deploying = False
            self.deploy_btn.configure(text="部署上线", bg="#238636", state="normal")
            self.update_deploy_btn()
            if data and data.startswith("http"):
                self.log("=" * 50)
                self.log("上线! " + data)
                self.log("=" * 50)
                self.show_success(data)
            else:
                self.log("X " + data)

    def log(self, msg):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def show_success(self, url):
        top = tk.Toplevel(self.root)
        top.title("部署成功")
        top.geometry("520x210")
        top.configure(bg="#0d1117")
        top.resizable(False, False)
        top.transient(self.root)
        top.grab_set()

        tk.Label(top, text="部署成功!", font=("Microsoft YaHei UI", 16, "bold"),
                 fg="#3fb950", bg="#0d1117").pack(pady=(24, 8))

        ue = ttk.Entry(top, font=("Consolas", 11), state="readonly", width=55)
        ue.insert(0, url)
        ue.pack(pady=(0, 16))

        bf = tk.Frame(top, bg="#0d1117")
        bf.pack()

        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(url)

        def open_():
            os.startfile(url)

        tk.Button(bf, text="复制链接", font=("Microsoft YaHei UI", 11),
                  fg="#fff", bg="#238636", relief="flat", cursor="hand2",
                  padx=24, pady=6, bd=0, command=copy).pack(side="left", padx=8)
        tk.Button(bf, text="浏览器打开", font=("Microsoft YaHei UI", 11),
                  fg="#c9d1d9", bg="#21262d", relief="flat", cursor="hand2",
                  padx=24, pady=6, bd=0, command=open_).pack(side="left", padx=8)

    def check_status(self):
        def _check():
            try:
                r = subprocess.run([NPX, "wrangler", "whoami"],
                                   capture_output=True, text=True, encoding="utf-8", timeout=15)
                if "not authenticated" in (r.stderr + r.stdout).lower():
                    self.root.after(0, lambda: self.log("未登录 Cloudflare - 终端运行 npx wrangler login"))
                else:
                    self.root.after(0, lambda: self.log("Cloudflare OK"))
            except FileNotFoundError:
                self.root.after(0, lambda: self.log("找不到 npx: " + NPX))
            except Exception as e:
                self.root.after(0, lambda: self.log("网络异常: " + str(e)))
        _check()


def main():
    root = TkinterDnD.Tk()
    DeployApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
