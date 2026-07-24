"""Dark interstellar utility app: IP lookup and Discord webhook sender."""

import html
import ipaddress
import json
import random
import re
import sqlite3
import sys
import threading
import time
import tkinter as tk
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
from urllib.request import Request, urlopen


BG = "#000104"
BLACK = "#030305"
PANEL = "#07070b"
PANEL_2 = "#0d0d14"
BORDER = "#2b2b3a"
LINE = "#181824"
TEXT = "#f2f2f5"
MUTED = "#8b8b9d"
ACTIVE = "#2a2b34"
SILVER = "#c7c7d4"
GREEN = "#62ff9d"
RED = "#ff5570"
WARN = "#9c9caa"
CREDIT = "Made with love by zick.py"


def lookup_ip(ip):
    ip = str(ipaddress.ip_address(ip.strip()))
    req = Request(f"https://ip.me/ip/{quote(ip, safe='')}", headers={"User-Agent": "Ethical-IP-Lookup/1.0"})
    page = urlopen(req, timeout=10).read().decode("utf-8", "replace")

    data = {"IP Address": ip}
    rows = re.findall(r"<th>\s*([^<:]+):\s*</th>\s*<td[^>]*>\s*<code>(.*?)</code>", page, re.S)
    for label, value in rows:
        value = html.unescape(re.sub(r"<.*?>", "", value)).strip()
        if value and value != "None":
            data[html.unescape(label).strip()] = value
    return data


def send_webhook(url, message):
    if not re.fullmatch(r"https://(discord(?:app)?\.com)/api/webhooks/\d+/[A-Za-z0-9_.-]+", url.strip()):
        raise ValueError("Enter a valid Discord webhook URL.")
    if not message.strip():
        raise ValueError("Enter a message to send.")

    payload = json.dumps({"content": message.strip(), "allowed_mentions": {"parse": []}}).encode("utf-8")
    req = Request(url.strip(), data=payload, headers={"Content-Type": "application/json", "User-Agent": "Ethical-IP-Lookup/1.0"}, method="POST")
    with urlopen(req, timeout=10) as response:
        if response.status not in (200, 204):
            raise RuntimeError(f"Discord returned HTTP {response.status}")


class PageParser(HTMLParser):
    def __init__(self, base_url):
        super().__init__()
        self.base_url = base_url
        self.title = ""
        self.description = ""
        self.links = []
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta" and attrs.get("name", "").lower() == "description":
            self.description = attrs.get("content", "").strip()
        elif tag == "a" and attrs.get("href"):
            link = urljoin(self.base_url, attrs["href"])
            if link.startswith(("http://", "https://")) and link not in self.links:
                self.links.append(link)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data.strip() + " "


def data_dir():
    if getattr(sys, "frozen", False):
        path = Path(sys.executable).resolve().parent / "source"
    else:
        path = Path(__file__).resolve().parent
    path.mkdir(exist_ok=True)
    return path


def init_database():
    db = data_dir() / "projectmarx.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS domain_research (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL,
                url TEXT NOT NULL,
                title TEXT,
                description TEXT,
                links TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
    return db


def research_domain(target):
    target = target.strip()
    if not target:
        raise ValueError("Enter a domain.")
    if "://" not in target:
        target = "https://" + target

    parsed = urlparse(target)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Enter a valid domain, like example.com.")
    if parsed.username or parsed.password:
        raise ValueError("Do not include credentials in the URL.")

    base = f"{parsed.scheme}://{parsed.netloc}/"
    rp = RobotFileParser()
    rp.set_url(urljoin(base, "/robots.txt"))
    try:
        rp.read()
        if not rp.can_fetch("ProjectMarX-EthicalResearch/1.0", base):
            raise PermissionError("robots.txt disallows fetching this homepage.")
    except PermissionError:
        raise
    except Exception:
        pass

    req = Request(base, headers={"User-Agent": "ProjectMarX-EthicalResearch/1.0"})
    page = urlopen(req, timeout=10).read(1_000_000).decode("utf-8", "replace")
    parser = PageParser(base)
    parser.feed(page)

    links = parser.links[:25]
    db = init_database()
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO domain_research (domain, url, title, description, links, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (parsed.netloc, base, parser.title.strip(), parser.description, json.dumps(links), time.strftime("%Y-%m-%d %H:%M:%S")),
        )
    return {
        "Domain": parsed.netloc,
        "URL": base,
        "Title": parser.title.strip() or "(none)",
        "Description": parser.description or "(none)",
        "Links Stored": str(len(links)),
        "Database": str(db),
    }


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Interstellar Utility")
        self.geometry("1080x700")
        self.minsize(900, 600)
        self.configure(bg=BG)
        self._stars = []
        self._active_tab = None
        self._loading = 0

        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_resize)

        self.after(80, self._show_welcome)
        self.after(70, self._animate_stars)

    def _on_resize(self, _event=None):
        self._draw_space()
        if self._active_tab:
            self._place_shell()

    def _draw_space(self):
        self.canvas.delete("space")
        w = max(self.canvas.winfo_width(), 1)
        h = max(self.canvas.winfo_height(), 1)

        for i in range(42):
            shade = min(13, 1 + i // 6)
            self.canvas.create_rectangle(0, i * h / 42, w, (i + 1) * h / 42, fill=f"#{shade:02x}{shade:02x}{shade + 2:02x}", outline="", tags="space")
        self.canvas.create_oval(w * 0.58, -h * 0.30, w * 1.20, h * 0.66, outline="#0f0f17", width=30, tags="space")
        self.canvas.create_oval(w * 0.62, -h * 0.20, w * 1.08, h * 0.54, outline="#2a2440", width=2, tags="space")
        self.canvas.create_line(0, h * 0.83, w, h * 0.62, fill="#101018", width=3, tags="space")
        self.canvas.create_line(0, h * 0.84, w, h * 0.63, fill="#050508", width=8, tags="space")

        if not self._stars:
            for _ in range(130):
                x = random.randint(0, w)
                y = random.randint(0, h)
                size = random.choice((1, 1, 1, 2))
                star = self.canvas.create_oval(x, y, x + size, y + size, fill=random.choice((SILVER, MUTED, ACTIVE)), outline="", tags="star")
                self._stars.append((star, random.uniform(0.12, 0.55)))
        self.canvas.tag_lower("space")

    def _animate_stars(self):
        h = max(self.canvas.winfo_height(), 1)
        for star, speed in self._stars:
            self.canvas.move(star, -speed, speed * 0.12)
            x1, y1, x2, _y2 = self.canvas.coords(star)
            if x2 < 0 or y1 > h:
                w = max(self.canvas.winfo_width(), 1)
                y = random.randint(0, h)
                size = random.choice((1, 2))
                x = w + random.randint(0, 50)
                self.canvas.coords(star, x, y, x + size, y + size)
        self.after(70, self._animate_stars)

    def _show_welcome(self):
        self.canvas.delete("ui")
        w = max(self.canvas.winfo_width(), 1080)
        h = max(self.canvas.winfo_height(), 700)
        self._loading = 0
        self._panel(w / 2 - 300, h / 2 - 178, 600, 356, "ui")
        self.canvas.create_text(w / 2, h / 2 - 104, text="INTERSTELLAR", fill=TEXT, font=("Segoe UI", 31, "bold"), tags="ui")
        self.canvas.create_text(w / 2, h / 2 - 66, text="ProjectMarX utility console", fill=SILVER, font=("Segoe UI", 13, "bold"), tags="ui")
        self.canvas.create_text(w / 2, h / 2 - 32, text="A sharp black-space interface for authorized actions", fill=MUTED, font=("Segoe UI", 11), tags="ui")
        self.canvas.create_rectangle(w / 2 - 212, h / 2 + 34, w / 2 + 212, h / 2 + 47, fill=BLACK, outline=LINE, tags="ui")
        self._bar = self.canvas.create_rectangle(w / 2 - 212, h / 2 + 34, w / 2 - 212, h / 2 + 47, fill=ACTIVE, outline="", tags="ui")
        self._boot = self.canvas.create_text(w / 2, h / 2 + 84, text="Loading orbital interface...", fill=GREEN, font=("Consolas", 10, "bold"), tags="ui")
        self.canvas.create_text(w / 2, h / 2 + 132, text=CREDIT, fill="#666676", font=("Segoe UI", 10), tags="ui")
        self._tick_welcome(w / 2 - 212, h / 2 + 34, 424)

    def _tick_welcome(self, x, y, width):
        self._loading += 4
        eased = 1 - (1 - min(self._loading, 100) / 100) ** 3
        self.canvas.coords(self._bar, x, y, x + width * eased, y + 13)
        if self._loading < 100:
            phases = ("Calibrating stars...", "Mounting panels...", "Routing tools...", "Finalizing UI...")
            self.canvas.itemconfigure(self._boot, text=phases[min(3, self._loading // 28)])
            self.after(34, self._tick_welcome, x, y, width)
        else:
            self.after(180, self._build_shell)

    def _panel(self, x, y, w, h, tag):
        self.canvas.create_rectangle(x + 10, y + 12, x + w + 10, y + h + 12, fill="#000000", outline="", tags=tag)
        self.canvas.create_rectangle(x, y, x + w, y + h, fill=PANEL, outline=BORDER, width=1, tags=tag)
        self.canvas.create_line(x, y, x + w, y, fill=ACTIVE, width=2, tags=tag)
        self.canvas.create_line(x + 20, y + h - 1, x + w - 20, y + h - 1, fill=LINE, width=1, tags=tag)

    def _build_shell(self):
        self.canvas.delete("ui")
        self.shell = tk.Frame(self.canvas, bg=BLACK, highlightthickness=1, highlightbackground=BORDER)
        self.sidebar = tk.Frame(self.shell, bg="#030306", width=270)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        self.content = tk.Frame(self.shell, bg=PANEL)
        self.content.pack(side="left", fill="both", expand=True)

        tk.Label(self.sidebar, text="INTERSTELLAR", bg="#030306", fg=TEXT, font=("Segoe UI", 20, "bold")).pack(anchor="w", padx=22, pady=(26, 2))
        tk.Label(self.sidebar, text="ProjectMarX console", bg="#030306", fg=SILVER, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=24, pady=(0, 24))

        self.tab_buttons = {}
        self._nav_button("Welcome", "welcome")
        self._nav_button("IP Lookup", "ip")
        self._nav_button("Domain Database", "domain")
        self._nav_button("Discord Webhook Sender", "webhook")

        tk.Label(self.sidebar, text=CREDIT, bg="#030306", fg="#777787", font=("Segoe UI", 9, "bold")).pack(side="bottom", anchor="w", padx=22, pady=(0, 22))
        tk.Label(self.sidebar, text="No mass sending. No mentions. Use only your own server webhook.", bg="#030306", fg="#6f6f80", wraplength=210, justify="left", font=("Segoe UI", 9)).pack(side="bottom", anchor="w", padx=22, pady=(0, 12))
        self._place_shell()
        self._switch_tab("welcome")

    def _place_shell(self):
        if not hasattr(self, "shell"):
            return
        w = max(self.canvas.winfo_width(), 900)
        h = max(self.canvas.winfo_height(), 600)
        self.canvas.delete("shell_window")
        self.canvas.create_window(34, 32, anchor="nw", width=w - 68, height=h - 64, window=self.shell, tags="shell_window")

    def _nav_button(self, label, key):
        btn = tk.Button(self.sidebar, text=label, command=lambda: self._switch_tab(key), bg="#07070b", fg=TEXT, activebackground="#141421", activeforeground=TEXT, relief="flat", anchor="w", font=("Segoe UI", 10, "bold"), padx=20, pady=13, bd=0)
        btn.pack(fill="x", padx=16, pady=4)
        self.tab_buttons[key] = btn

    def _switch_tab(self, key):
        self._active_tab = key
        for child in self.content.winfo_children():
            child.destroy()
        for name, btn in self.tab_buttons.items():
            btn.configure(bg=ACTIVE if name == key else "#07070b", fg=TEXT)
        {"welcome": self._welcome_tab, "ip": self._ip_tab, "domain": self._domain_tab, "webhook": self._webhook_tab}[key]()

    def _header(self, title, subtitle):
        tk.Label(self.content, text=title, bg=PANEL, fg=TEXT, font=("Segoe UI", 26, "bold")).pack(anchor="w", padx=36, pady=(32, 4))
        tk.Label(self.content, text=subtitle, bg=PANEL, fg=MUTED, font=("Segoe UI", 11)).pack(anchor="w", padx=38, pady=(0, 24))

    def _welcome_tab(self):
        self._header("Welcome to ProjectMarX", "A dark, local utility console for authorized research and admin workflows.")
        card = self._card_frame(self.content)
        card.pack(fill="both", expand=True, padx=34, pady=(0, 34))
        tk.Label(card, text="ProjectMarX purpose", bg=PANEL_2, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=26, pady=(28, 10))
        tk.Label(card, text="ProjectMarX is built for lawful, owner-authorized lookup and lightweight public-domain research. It helps you inspect public IP metadata, save basic website homepage metadata into a local database, and send a single Discord webhook message to your own server.", bg=PANEL_2, fg=MUTED, wraplength=760, justify="left", font=("Segoe UI", 12)).pack(anchor="w", padx=26)
        tk.Label(card, text="It is not for leaked data, credential dumps, private accounts, or scraping services you do not own or have permission to research.", bg=PANEL_2, fg=WARN, wraplength=760, justify="left", font=("Consolas", 11)).pack(anchor="w", padx=26, pady=(28, 0))
        tk.Label(card, text=CREDIT, bg=PANEL_2, fg="#777787", font=("Segoe UI", 10, "bold")).pack(side="bottom", anchor="w", padx=26, pady=24)

    def _ip_tab(self):
        self._header("IP Lookup", "Enter an authorized public IP address. This app never auto-detects your IP.")
        card = self._card_frame(self.content)
        card.pack(fill="both", expand=True, padx=34, pady=(0, 34))

        row = tk.Frame(card, bg=PANEL_2)
        row.pack(anchor="w", padx=24, pady=(24, 12))
        self.ip_entry = self._entry(row, 34)
        self.ip_entry.pack(side="left", ipady=9, padx=(0, 10))
        self.ip_entry.insert(0, "8.8.8.8")
        self.ip_entry.bind("<Return>", lambda _e: self._start_ip_lookup())
        self.ip_button = self._button(row, "LOOKUP", self._start_ip_lookup)
        self.ip_button.pack(side="left", ipady=8)
        self.ip_reset = self._button(row, "SEARCH ANOTHER IP", self._reset_ip, dark=True)

        self.ip_status = self._status(card, "Ready")
        self.ip_output = self._log(card, height=15)

    def _start_ip_lookup(self):
        ip = self.ip_entry.get().strip()
        if not ip:
            self._set_label(self.ip_status, "Enter an IP address.", RED)
            return
        self.ip_button.configure(state="disabled", text="SCANNING")
        self.ip_reset.pack_forget()
        self._set_label(self.ip_status, "Validating IP and contacting ip.me...", SILVER)
        self._set_text(self.ip_output, "")
        threading.Thread(target=self._ip_worker, args=(ip,), daemon=True).start()

    def _ip_worker(self, ip):
        try:
            result = lookup_ip(ip)
            if len(result) == 1:
                self.after(0, self._finish_ip, "No location data returned.", RED)
                return
            longest = max(len(k) for k in result)
            text = "\n".join(f"{k:<{longest}}  {v}" for k, v in result.items())
            self.after(0, self._finish_ip, text, GREEN)
        except ValueError:
            self.after(0, self._finish_ip, "Invalid IP address.", RED)
        except Exception as exc:
            self.after(0, self._finish_ip, f"Lookup failed: {exc}", RED)

    def _finish_ip(self, text, color):
        self.ip_button.configure(state="normal", text="LOOKUP")
        self.ip_reset.pack(side="left", ipady=8, padx=(10, 0))
        self._set_label(self.ip_status, "Complete" if color == GREEN else "Error", color)
        self._set_text(self.ip_output, text)

    def _reset_ip(self):
        self.ip_entry.delete(0, "end")
        self._set_text(self.ip_output, "")
        self._set_label(self.ip_status, "Ready", GREEN)
        self.ip_reset.pack_forget()
        self.ip_entry.focus_set()

    def _domain_tab(self):
        self._header("Domain Database", "Ethical public homepage research. Enter only domains you own or are authorized to inspect.")
        card = self._card_frame(self.content)
        card.pack(fill="both", expand=True, padx=34, pady=(0, 34))

        tk.Label(card, text="Target domain", bg=PANEL_2, fg=MUTED, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=24, pady=(22, 5))
        row = tk.Frame(card, bg=PANEL_2)
        row.pack(anchor="w", padx=24, pady=(0, 12))
        self.domain_entry = self._entry(row, 48)
        self.domain_entry.pack(side="left", ipady=9, padx=(0, 10))
        self.domain_entry.insert(0, "example.com")
        self.domain_entry.bind("<Return>", lambda _e: self._start_domain())
        self.domain_button = self._button(row, "SAVE HOMEPAGE DATA", self._start_domain)
        self.domain_button.pack(side="left", ipady=8)

        tk.Label(card, text="Scope: homepage only, robots.txt checked, no login pages, no leaked data, no crawling.", bg=PANEL_2, fg=WARN, wraplength=760, justify="left", font=("Segoe UI", 10)).pack(anchor="w", padx=24, pady=(0, 10))
        self.domain_status = self._status(card, "Ready")
        self.domain_log = self._log(card, height=13)

    def _start_domain(self):
        target = self.domain_entry.get().strip()
        self.domain_button.configure(state="disabled", text="SAVING")
        self._set_text(self.domain_log, "Normalizing target...\nChecking robots.txt...\nFetching homepage only...\n")
        self._set_label(self.domain_status, "Researching...", SILVER)
        threading.Thread(target=self._domain_worker, args=(target,), daemon=True).start()

    def _domain_worker(self, target):
        try:
            result = research_domain(target)
            longest = max(len(k) for k in result)
            text = "\n".join(f"{k:<{longest}}  {v}" for k, v in result.items())
            self.after(0, self._finish_domain, text, GREEN)
        except Exception as exc:
            self.after(0, self._finish_domain, f"Failed: {exc}", RED)

    def _finish_domain(self, text, color):
        self.domain_button.configure(state="normal", text="SAVE HOMEPAGE DATA")
        self._set_label(self.domain_status, "Saved" if color == GREEN else "Error", color)
        self._append_log(self.domain_log, text + "\n")

    def _webhook_tab(self):
        self._header("Discord Webhook Sender", "Use only a webhook from your own Discord server. Sends one message per click.")
        card = self._card_frame(self.content)
        card.pack(fill="both", expand=True, padx=34, pady=(0, 34))

        tk.Label(card, text="Webhook URL", bg=PANEL_2, fg=MUTED, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=24, pady=(22, 5))
        self.webhook_url = self._entry(card, 78)
        self.webhook_url.pack(anchor="w", padx=24, ipady=8)

        tk.Label(card, text="Message", bg=PANEL_2, fg=MUTED, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=24, pady=(16, 5))
        self.webhook_message = tk.Text(card, bg=BLACK, fg=TEXT, insertbackground=SILVER, relief="flat", height=5, width=78, font=("Segoe UI", 11), padx=12, pady=10)
        self.webhook_message.pack(anchor="w", padx=24)

        row = tk.Frame(card, bg=PANEL_2)
        row.pack(anchor="w", padx=24, pady=16)
        self.webhook_button = self._button(row, "SEND MESSAGE", self._start_webhook)
        self.webhook_button.pack(side="left", ipady=8)
        self.webhook_clear = self._button(row, "CLEAR", self._clear_webhook, dark=True)
        self.webhook_clear.pack(side="left", ipady=8, padx=(10, 0))

        self.webhook_status = self._status(card, "Ready")
        self.webhook_log = self._log(card, height=9)

    def _start_webhook(self):
        url = self.webhook_url.get().strip()
        message = self.webhook_message.get("1.0", "end").strip()
        self.webhook_button.configure(state="disabled", text="SENDING")
        self._set_text(self.webhook_log, "Preparing request...\nChecking webhook URL...\n")
        self._set_label(self.webhook_status, "Preparing...", SILVER)
        threading.Thread(target=self._webhook_worker, args=(url, message), daemon=True).start()

    def _webhook_worker(self, url, message):
        try:
            self.after(0, self._append_log, self.webhook_log, "Mentions disabled for safety.\nSending one message...\n")
            send_webhook(url, message)
            self.after(0, self._finish_webhook, "Message sent successfully.", GREEN)
        except Exception as exc:
            self.after(0, self._finish_webhook, f"Failed: {exc}", RED)

    def _finish_webhook(self, text, color):
        self.webhook_button.configure(state="normal", text="SEND MESSAGE")
        self._set_label(self.webhook_status, "Complete" if color == GREEN else "Error", color)
        self._append_log(self.webhook_log, text + "\n")

    def _clear_webhook(self):
        self.webhook_url.delete(0, "end")
        self.webhook_message.delete("1.0", "end")
        self._set_text(self.webhook_log, "")
        self._set_label(self.webhook_status, "Ready", GREEN)

    def _card_frame(self, parent):
        return tk.Frame(parent, bg=PANEL_2, highlightthickness=1, highlightbackground=BORDER)

    def _entry(self, parent, width):
        return tk.Entry(parent, width=width, bg=BLACK, fg=TEXT, insertbackground=SILVER, relief="flat", font=("Segoe UI", 12), highlightthickness=1, highlightbackground=LINE, highlightcolor=ACTIVE)

    def _button(self, parent, text, command, dark=False):
        return tk.Button(parent, text=text, command=command, bg=PANEL if dark else ACTIVE, fg=TEXT, activebackground="#1b1b29", activeforeground=TEXT, relief="flat", font=("Segoe UI", 10, "bold"), padx=18, bd=0)

    def _status(self, parent, text):
        label = tk.Label(parent, text=text, bg=PANEL_2, fg=GREEN, font=("Consolas", 10))
        label.pack(anchor="w", padx=24, pady=(4, 10))
        return label

    def _log(self, parent, height):
        box = tk.Text(parent, bg=BLACK, fg=TEXT, insertbackground=SILVER, relief="flat", wrap="word", height=height, width=82, font=("Consolas", 11), padx=14, pady=12)
        box.configure(state="disabled")
        box.pack(anchor="w", fill="both", expand=True, padx=24, pady=(0, 24))
        return box

    def _set_label(self, label, text, color):
        label.configure(text=text, fg=color)

    def _set_text(self, widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def _append_log(self, widget, text):
        widget.configure(state="normal")
        widget.insert("end", text)
        widget.see("end")
        widget.configure(state="disabled")


if __name__ == "__main__":
    App().mainloop()
