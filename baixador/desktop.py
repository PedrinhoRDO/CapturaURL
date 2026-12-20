import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from media import (
    AUDIO,
    DIRECT_EXTS,
    IMAGE_EXTS,
    OPTIONAL,
    site_defaults,
    QUALITY_FORMATS,
    ROOT,
    Problem,
    destination,
    domain,
    engines,
    inspect_media,
    profile,
    profile_covers,
    InstagramOverview,
    safe,
    transfer,
    validate,
)
from PySide6.QtCore import (
    QFile,
    QIODevice,
    QLockFile,
    QObject,
    Qt,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

HERE = Path(__file__).parent
from updates import VERSION, latest, download
import os
import subprocess

DISPLAY_VERSION = "V" + VERSION

DEFAULT = dict(
    theme="light",
    igBrowser="",
    motion=True,
    dest=str(
        Path.home() / "Downloads" / "CapturaURL"
        if os.environ.get("CAPTURAURL_INSTALLED")
        else ROOT / "downloads"
    ),
    fmt="mp4",
    quality="best",
    privacy="clean",
    parallel=2,
    collision=0,
    organize=True,
    reveal=False,
    sites=site_defaults({}),
)
MODES = ["clean", "shuffle", "strip", "keep"]


def options(d):
    if (
        d["fmt"] not in ("mp4", "mp3", "m4a")
        or d["privacy"] not in MODES
        or d["quality"]
        not in (QUALITY_FORMATS if d["fmt"] == "mp4" else ["128", "192", "320"])
    ):
        raise Problem("Opções incompatíveis.")
    destination(d["dest"])


BROWSERS = {"firefox": "firefox.exe", "chrome": "chrome.exe", "edge": "msedge.exe"}


def browser_path(browser):
    import winreg

    if browser not in BROWSERS:
        raise Problem("Selecione um navegador.")
    name = BROWSERS[browser]
    key = rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{name}"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, key) as entry:
                path = Path(winreg.QueryValueEx(entry, "")[0].strip('"'))
            if path.is_absolute() and path.name.lower() == name and path.is_file():
                return path
        except OSError:
            continue
    raise Problem("Navegador não encontrado. Confira a instalação.")


def settings(d):
    options(d)
    if d.get("igBrowser") not in ("", *BROWSERS):
        raise Problem("Navegador inválido.")
    if (
        type(d["parallel"]) != int
        or not 1 <= d["parallel"] <= 5
        or d["collision"] not in range(3)
    ):
        raise Problem("Use de 1 a 5 downloads simultâneos.")
    for key in d["sites"]:
        if domain(key) != key:
            raise Problem("Domínio inválido.")
    return {k: d[k] for k in DEFAULT}


def message(e):
    if isinstance(e, Problem):
        return str(e)
    if isinstance(e, PermissionError):
        return "Sem permissão para gravar. Escolha outra pasta."
    if isinstance(e, OSError):
        return "Falha de conexão ou de gravação. Confira a rede e o destino."
    return "Não foi possível processar a resposta da fonte."


class Bridge(QObject):
    event = Signal(str)
    completed = Signal(object)
    tick = Signal(str, int, str)

    def __init__(self, view, data):
        super().__init__(view)
        self.view = view
        self.file = data / "estado.json"
        self.update_info = None
        self.pool = ThreadPoolExecutor(max_workers=10)
        state = json.loads(self.file.read_text("utf8")) if self.file.exists() else {}
        self.cfg = {**DEFAULT, **state.get("cfg", {})}
        self.cfg["sites"] = site_defaults(self.cfg["sites"])
        self.history = state.get("history", [])
        self.jobs = state.get("pending", [])
        self.requests = {}
        self.verified = {}
        self.profile_scope = None
        self.profile_tabs = {}
        self.active_tab = None
        self.profile_revision = 0
        self.completed.connect(self.finish)
        self.tick.connect(self.progress)
        self.closing = False
        self.dirty = False

    def save(self):
        pending = [
            dict(
                id=j["id"],
                name=j["name"],
                fmt=j["fmt"],
                privacy=j["privacy"],
                quality=j["quality"],
                status="interrupted",
                pct=0,
                detail="Interrompido. Verifique o link novamente.",
            )
            for j in self.jobs
        ]
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                dict(cfg=self.cfg, history=self.history, pending=pending),
                ensure_ascii=False,
            ),
            "utf8",
        )
        tmp.replace(self.file)

    def emit(self, kind, **data):
        self.event.emit(json.dumps(dict(kind=kind, **data)))

    def submit(self, key, fn, *args):
        if key in self.requests:
            self.requests[key].set()
        stop = threading.Event()
        self.requests[key] = stop

        def do():
            try:
                result = fn(stop, *args)
                err = ""
            except Exception as exc:
                result = None
                err = message(exc)
            self.completed.emit((key, stop, result, err))

        self.pool.submit(do)

    @Slot(object)
    def finish(self, payload):
        key, stop, result, err = payload
        if self.requests.get(key) != stop:
            return
        del self.requests[key]
        if key == "engines":
            self.emit("engines", value=result or {}, error=err, version=DISPLAY_VERSION)
            if not self.closing and os.environ.get("CAPTURAURL_INSTALLED"):
                self.check_release()
        elif key in ("latest", "installer"):
            if not self.closing:
                if key == "latest":
                    self.update_info = result
                text = (
                    "Consulta indisponível. Tente novamente."
                    if err
                    else "Versão atual instalada."
                )
                if self.update_info:
                    text = (
                        "Falha na atualização. Tente novamente."
                        if err
                        else "Disponível " + self.update_info[0]
                    )
                if key == "installer" and result:
                    if self.jobs or self.dirty:
                        text = "Conclua as tarefas e salve as alterações antes de atualizar."
                    else:
                        try:
                            subprocess.Popen([str(result)], cwd=result.parent)
                            QTimer.singleShot(0, self.view.close)
                        except OSError:
                            text = "Não foi possível abrir o instalador."
                self.emit(
                    "release", text=text, busy=False, available=bool(self.update_info)
                )
        elif key == "covers":
            if not stop.is_set():
                self.emit("covers", value=result, error=err)
        elif key.startswith("profile:"):
            if not stop.is_set():
                tab = int(key.split(":")[1])
                self.profile_tabs[tab] = result, err
                if tab == self.active_tab:
                    self.present_profile(tab)
                else:
                    self.emit("profileReady", tab=tab, revision=self.profile_revision)
        elif key == "video":
            if not stop.is_set():
                if result:
                    self.verified[key] = result
                public = {k: v for k, v in (result or {}).items() if k != "url"}
                self.emit(key, value=public, error=err)
        else:
            j = next(i for i in self.jobs if i["id"] == key)
            if err:
                j.update(status="failed", detail=err)
            else:
                self.jobs.remove(j)
                if result:
                    self.history.insert(
                        0,
                        dict(
                            id=key,
                            title=Path(result["path"]).stem,
                            author=j["author"],
                            when=datetime.now().isoformat(timespec="seconds"),
                            **result,
                        ),
                    )
                    self.emit(
                        "toast",
                        text=result["warning"]
                        or "Salvo • " + Path(result["path"]).stem,
                    )
                    if j["reveal"] and not self.closing:
                        QDesktopServices.openUrl(
                            QUrl.fromLocalFile(str(Path(result["path"]).parent))
                        )
                else:
                    self.emit("toast", text="Arquivo existente ignorado.")
            try:
                self.save()
            except OSError:
                self.emit("toast", text="Falha ao persistir o histórico local.")
            self.refresh()
            self.pump()
        if self.closing and not self.requests:
            QTimer.singleShot(0, self.view.close)

    @Slot(str, int, str)
    def progress(self, key, pct, detail):
        for job in self.jobs:
            if (
                key == job["id"]
                and job["status"] == "running"
                and (job["pct"], job["detail"]) != (pct, detail)
            ):
                job.update(pct=max(job["pct"], pct), detail=detail)
                self.queue()

    def queue(self):
        self.emit(
            "queue",
            value=[
                {
                    k: j[k]
                    for k in (
                        "id",
                        "name",
                        "fmt",
                        "quality",
                        "privacy",
                        "pct",
                        "status",
                        "detail",
                    )
                }
                for j in self.jobs
            ],
        )

    def refresh(self):
        self.emit(
            "history",
            value=[dict(h, exists=Path(h["path"]).is_file()) for h in self.history],
        )

    def pump(self):
        if self.closing:
            return
        n = sum(j["id"] in self.requests for j in self.jobs)
        for j in self.jobs:
            if n >= self.cfg["parallel"]:
                break
            if j["status"] == "pending":
                key = j["id"]
                j.update(status="running", detail="Iniciando", sites=self.cfg["sites"])
                self.submit(
                    key, transfer, j, lambda p, t, k=key: self.tick.emit(k, p, t)
                )
                n += 1
        self.queue()

    def clear_profile(self):
        self.profile_scope = None
        self.profile_tabs.clear()
        self.overview = None
        self.active_tab = None
        self.verified.pop("perfil", None)
        for key, stop in self.requests.items():
            if key.startswith("profile:") or key == "covers":
                stop.set()

    def present_profile(self, tab):
        result, error = self.profile_tabs[tab]
        public = {}
        if result:
            self.verified["perfil"] = result
            public = {k: v for k, v in result.items() if k not in ("url", "items")}
            public["items"] = [
                {k: item[k] for k in ("group", "date", "photo", "title")}
                for item in result["items"]
            ]
        self.emit(
            "perfil", value=public, error=error, tab=tab, revision=self.profile_revision
        )

    def inspect_profile(self, d):
        url, tab, browser = d["url"], d["tab"], d.get("browser", "")
        sites = dict(self.cfg["sites"])
        scope = (url, browser, sites)
        if "covers" in self.requests:
            self.requests["covers"].set()
        self.verified.pop("perfil", None)
        self.profile_revision = d.get("revision", 0)
        if self.profile_scope != scope or d.get("refresh"):
            self.clear_profile()
            self.profile_scope = scope
            self.overview = InstagramOverview()
        self.active_tab = tab
        if tab in self.profile_tabs:
            self.present_profile(tab)
            return
        from urllib.parse import urlsplit

        try:
            u = urlsplit(url)
            full = u.hostname in (
                "www.instagram.com",
                "instagram.com",
                "m.instagram.com",
            ) and not u.path.strip("/").startswith("stories/")
        except ValueError:
            full = False

        def load(stop, section, header):
            return dict(
                profile(stop, url, sites, section, browser, overview=header),
                url=url,
                tab=section,
            )

        sections = [tab] + ([n for n in (1, 2, 3) if n != tab] if full else [])
        for section in sections:
            key = f"profile:{section}"
            pending = self.requests.get(key)
            if section not in self.profile_tabs and (not pending or pending.is_set()):
                self.submit(key, load, section, self.overview if full else None)

    def enqueue(self, d):
        key = d["screen"]
        m = self.verified.get(key)
        options(d)
        if not m or m["url"] != d["url"] or (key == "perfil" and m["tab"] != d["tab"]):
            raise Problem("Verifique o link novamente.")
        if key == "perfil":
            items = [m["items"][i] for i in dict.fromkeys(d["indices"])]
        else:
            items = [m]
        if not items:
            raise Problem("Selecione algum conteúdo.")
        jobs = []
        for n, item in enumerate(items, 1):
            validate(item["url"], self.cfg["sites"])
            name = f"{n:03}_{item['title']}" if key == "perfil" else d["name"].strip()
            if not name:
                raise Problem("Informe o nome do arquivo.")
            j = {
                k: v
                for k, v in item.items()
                if k not in ("thumb", "description", "cover")
            }
            j.update({k: self.cfg[k] for k in ("collision", "organize", "reveal")})
            j.update(
                id=uuid4().hex,
                name=safe(name),
                fmt="foto" if item.get("photo") else d["fmt"],
                quality=d["quality"],
                privacy=d["privacy"],
                dest=d["dest"],
                status="pending",
                detail="Aguardando",
                pct=0,
            )
            jobs.append(j)
        at = 0 if d.get("now") else len(self.jobs)
        self.jobs[at:at] = jobs
        try:
            self.save()
        except OSError:
            del self.jobs[at : at + len(jobs)]
            raise
        self.pump()
        if key == "video":
            self.verified.pop(key, None)
        self.emit("added", screen=key, now=d.get("now", False), count=len(jobs))

    def check_release(self):
        if "latest" in self.requests or "installer" in self.requests:
            return
        if self.update_info:
            if self.jobs or self.dirty:
                raise Problem("Esvazie a fila e salve ou cancele as alterações.")
            if (
                QMessageBox.question(
                    self.view,
                    "Atualizar CapturaURL",
                    "Baixar e verificar "
                    + self.update_info[0]
                    + " e fechar o aplicativo para instalar?",
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
            self.submit("installer", download, self.update_info)
        else:
            self.submit("latest", latest)
        self.emit(
            "release",
            text="Consultando o GitHub…"
            if not self.update_info
            else "Baixando e verificando…",
            busy=True,
            available=bool(self.update_info),
        )

    def record(self, d):
        h = next(h for h in self.history if h["id"] == d["id"])
        p = Path(h["path"])
        if p.suffix.lower() not in DIRECT_EXTS | AUDIO | IMAGE_EXTS:
            raise Problem("Tipo inválido.")
        if d["action"] == "locate":
            new = QFileDialog.getOpenFileName(
                self.view, "Localizar arquivo", str(p.parent), f"Mídia (*{p.suffix})"
            )[0]
            if (
                new
                and Path(new).suffix.lower() == p.suffix.lower()
                and Path(new).is_file()
            ):
                h.update(path=new, size=Path(new).stat().st_size)
                self.save()
        elif p.is_file():
            if not QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(p if d["action"] == "open" else p.parent))
            ):
                raise Problem("O Windows não conseguiu abrir o item.")
        self.refresh()

    @Slot(str)
    def request(self, raw):
        try:
            if self.closing:
                return
            d = json.loads(raw)
            op = d["op"]
            if op == "boot":
                self.emit("settings", cfg=self.cfg, defaults=DEFAULT, optional=OPTIONAL)
                self.queue()
                self.refresh()
                self.submit("engines", engines)
            elif op == "openInstagram":
                validate("https://www.instagram.com/", self.cfg["sites"])
                subprocess.Popen(
                    [str(browser_path(d["browser"])), "https://www.instagram.com/"]
                )
            elif op == "update":
                self.check_release()
            elif op == "window":
                v = self.view
                {
                    "min": v.showMinimized,
                    "max": v.showNormal if v.isMaximized() else v.showMaximized,
                    "close": v.close,
                    "move": v.windowHandle().startSystemMove,
                    "resize": lambda: v.windowHandle().startSystemResize(
                        Qt.Edge.RightEdge | Qt.Edge.BottomEdge
                    ),
                }[d["action"]]()
            elif op == "browse":
                path = QFileDialog.getExistingDirectory(
                    self.view, "Escolher pasta", self.cfg["dest"]
                )
                if path:
                    self.emit("folder", key=d["key"], value=str(destination(path)))
            elif op == "dirty":
                self.dirty = d["value"]
            elif op == "save":
                old = self.cfg
                self.cfg = settings(d["cfg"])
                try:
                    self.save()
                except OSError:
                    self.cfg = old
                    raise
                if (
                    old["sites"] != self.cfg["sites"]
                    or old["igBrowser"] != self.cfg["igBrowser"]
                ):
                    self.clear_profile()
                self.emit("settings", cfg=self.cfg, defaults=DEFAULT, optional=OPTIONAL)
                self.emit("toast", text="Alterações salvas")
                self.pump()
            elif op == "domain":
                name = domain(d["value"])
                if name in d["sites"]:
                    raise Problem("Domínio já cadastrado.")
                self.emit("domain", value=name)
            elif op == "covers":
                m = self.verified.get("perfil")
                if not m:
                    return
                indices = list(dict.fromkeys(d["indices"]))[:12]
                entries = [
                    (n, m["items"][n])
                    for n in indices
                    if type(n) is int and 0 <= n < len(m["items"])
                ]
                self.submit(
                    "covers", profile_covers, entries, self.cfg["sites"], d["page"]
                )
            elif op == "stopCovers":
                if "covers" in self.requests:
                    self.requests["covers"].set()
            elif op in ("clear", "inspect"):
                key = d["screen"]
                if key == "perfil":
                    if op == "clear":
                        self.clear_profile()
                    else:
                        self.inspect_profile(d)
                else:
                    self.verified.pop("video", None)
                    if "video" in self.requests:
                        self.requests["video"].set()
                    if op == "inspect":
                        self.submit("video", inspect_media, d["url"], self.cfg["sites"])
            elif op == "enqueue":
                self.enqueue(d)
            elif op == "job":
                j = next(i for i in self.jobs if i["id"] == d["id"])
                if j["id"] in self.requests:
                    self.requests[j["id"]].set()
                    j.update(status="stopping", detail="Cancelando")
                elif d["action"] == "retry" and j["status"] == "failed":
                    j.update(status="pending", pct=0, detail="Aguardando")
                else:
                    self.jobs.remove(j)
                self.save()
                self.pump()
            elif op == "record":
                self.record(d)
            elif op == "refresh":
                self.refresh()
        except Exception as e:
            self.emit("toast", text=message(e))


class LocalPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main):
        return main and url.scheme() == "data" and not getattr(self, "sealed", False)

    def createWindow(self, *args):
        return None


def apply_taskbar_icon(view):
    """Keep the native top-level icon independent of WebEngine's page icon."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    user = ctypes.windll.user32
    load = user.LoadImageW
    load.argtypes = [
        wintypes.HINSTANCE,
        wintypes.LPCWSTR,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    load.restype = wintypes.HICON
    send = user.SendMessageW
    send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    send.restype = ctypes.c_ssize_t
    hwnd = int(view.winId())
    for slot, metric in ((0, 49), (1, 11)):
        size = user.GetSystemMetrics(metric)
        icon = load(None, str(HERE / "logo.ico"), 1, size, size, 0x10)
        if icon:
            send(hwnd, 0x80, slot, icon)
            view.destroyed.connect(
                lambda *_, handle=icon: user.DestroyIcon(wintypes.HICON(handle))
            )


class Window(QWebEngineView):
    def __init__(self, data):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self.setWindowTitle("CapturaURL")
        self.setWindowIcon(QIcon(str(HERE / "logo.ico")))
        self.setMinimumSize(820, 560)
        self.resize(980, 680)
        self.setAcceptDrops(False)
        page = LocalPage(self)
        self.setPage(page)
        for name in (
            "LocalContentCanAccessFileUrls",
            "LocalContentCanAccessRemoteUrls",
            "JavascriptCanOpenWindows",
            "LocalStorageEnabled",
        ):
            page.settings().setAttribute(
                getattr(QWebEngineSettings.WebAttribute, name), False
            )
        self.channel = QWebChannel(self)
        self.bridge = Bridge(self, data)
        self.channel.registerObject("app", self.bridge)
        page.setWebChannel(self.channel)
        f = QFile(":/qtwebchannel/qwebchannel.js")
        if not f.open(QIODevice.OpenModeFlag.ReadOnly):
            raise RuntimeError("Qt WebChannel indisponível.")
        js = bytes(f.readAll()).decode() + "\n" + (HERE / "app.js").read_text("utf8")
        css = (HERE / "app.css").read_text("utf8")
        html = (HERE / "app.html").read_text("utf8")
        csp = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">"""
        html = (
            html.replace("<head>", "<head>" + csp)
            .replace("</style>", css + "</style>")
            .replace("v1.0", DISPLAY_VERSION)
        )
        if not self.bridge.cfg["motion"]:
            html = html.replace("<body>", '<body class="no-motion">')
        if self.bridge.cfg["theme"] == "blue":
            html = html.replace('class="splash-card"', 'class="splash-card theme-blue"')
        page.loadFinished.connect(lambda ok: setattr(page, "sealed", True))
        self.setHtml(html.replace("</body>", "<script>" + js + "</script></body>"))

    def contextMenuEvent(self, event):
        from PySide6.QtWidgets import QMenu

        req = self.lastContextMenuRequest()
        if not req or not (req.isContentEditable() or req.selectedText()):
            return
        menu = QMenu(self)
        actions = QWebEnginePage.WebAction
        commands = [(actions.Copy, "Copiar")]
        if req.isContentEditable():
            commands = [
                (actions.Undo, "Desfazer"),
                (actions.Redo, "Refazer"),
                None,
                (actions.Cut, "Recortar"),
                (actions.Copy, "Copiar"),
                (actions.Paste, "Colar"),
                None,
                (actions.SelectAll, "Selecionar tudo"),
            ]
        for entry in commands:
            if not entry:
                menu.addSeparator()
                continue
            code, label = entry
            action = self.pageAction(code)
            item = menu.addAction(label)
            item.setEnabled(action.isEnabled())
            item.triggered.connect(action.trigger)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def closeEvent(self, e):
        b = self.bridge
        if not b.closing and (
            b.dirty or any(j["status"] in ("running", "pending") for j in b.jobs)
        ):
            dialog = QMessageBox(self)
            dialog.setWindowTitle("Fechar CapturaURL")
            dialog.setText(
                "Descartar alterações não salvas e interromper tarefas? Para retomar, será preciso verificar os links novamente."
            )
            dialog.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            dialog.button(QMessageBox.StandardButton.Yes).setText("Fechar")
            dialog.button(QMessageBox.StandardButton.No).setText("Continuar usando")
            dialog.setDefaultButton(QMessageBox.StandardButton.No)
            if dialog.exec() != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
        b.closing = True
        if b.requests:
            for stop in b.requests.values():
                stop.set()
            e.ignore()
            return
        b.pool.shutdown(wait=False)
        super().closeEvent(e)


def main():
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "CapturaURL.Open.Windows"
            if os.environ.get("CAPTURAURL_INSTALLED")
            else "CapturaURL.Development"
        )
        if os.environ.get("CAPTURAURL_INSTALLED"):
            ctypes.windll.kernel32.CreateMutexW(
                None, False, "CapturaURL.Open.Windows.Running"
            )
    app = QApplication(sys.argv)
    app.setApplicationName("CapturaURL")
    app.setWindowIcon(QIcon(str(HERE / "logo.ico")))
    data = (
        Path(os.environ["LOCALAPPDATA"]) / "CapturaURL" / "dados"
        if os.environ.get("CAPTURAURL_INSTALLED")
        else ROOT / "dados"
    )
    data.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(data / "janela.lock"))
    if not lock.tryLock(0):
        QMessageBox.information(None, "CapturaURL", "Esta versão já está aberta.")
        return 1
    try:
        view = Window(data)
    except Exception as exc:
        QMessageBox.critical(
            None,
            "CapturaURL",
            "Não foi possível iniciar. Verifique dados/estado.json e reinstale o aplicativo.\n"
            + type(exc).__name__,
        )
        return 1
    view.loadFinished.connect(lambda ok: apply_taskbar_icon(view))
    view.showMaximized()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
