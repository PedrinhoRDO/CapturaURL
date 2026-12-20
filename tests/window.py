from sample import *
from desktop import Window, QApplication, DEFAULT
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog

app = QApplication([])
out = Path("work/final")
out.mkdir(exist_ok=True, parents=True)


def pause(ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def js(code):
    answer = []
    view.page().runJavaScript(
        "JSON.stringify((()=>{" + code + "})())", 0, answer.append
    )
    start = time.monotonic()
    while not answer:
        pause(10)
        assert time.monotonic() - start < 15, code
    return json.loads(answer[0] or "null")


def wait(expr, timeout=65):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if js("return !!(" + expr + ")"):
            return
        pause(120)
    raise AssertionError((expr, js("return document.body.innerText.slice(-850)")))


def snap(name, delay=450):
    pause(delay)
    assert view.grab().save(str(out / (name + ".png")))
    print(
        name,
        view.width(),
        view.height(),
        js(
            "return [...document.querySelectorAll('.screen.active .form-scroll,.screen.active .card')].map(x=>[x.clientHeight,x.scrollHeight,x.scrollWidth-x.clientWidth])"
        ),
        flush=True,
    )


def field(k, v):
    js(f"id('{k}').value={json.dumps(v)};id('{k}').dispatchEvent(new Event('input'));")


def click(sel):
    js(f"document.querySelector({json.dumps(sel)}).click()")


def test(data, url):
    global view
    view = Window(data)
    view.showMaximized()
    wait("typeof config!=='undefined' && config")
    snap("abertura", 250)
    wait("id('splashCard').classList.contains('finishing')")
    snap("transicao", 260)
    wait("!$('.app-body').inert")
    snap("max")
    assert js("return document.activeElement===id('videoUrlInput')")
    QTest.keyClick(view.focusProxy(), Qt.Key.Key_Tab)
    pause(150)
    assert js("return document.activeElement===id('videoUrlInput').nextElementSibling")
    print("TAB OK")
    view.showNormal()
    view.resize(980, 680)
    pause(350)
    print("DPR", view.devicePixelRatioF())
    field("videoUrlInput", "invalido")
    click("#videoUrlInput+button")
    wait("!id('videoUrlInput').nextElementSibling.disabled")
    snap("erro")
    field("videoUrlInput", url + "/sample.mp4")
    click("#videoUrlInput+button")
    wait("video")
    snap("video")
    print("thumb", js("return video.thumb.length"))
    click("#detailsToggleBtn")
    snap("detalhes")
    click("#detailsToggleBtn")
    click(".custom-select-wrap button")
    snap("menu")
    click('[data-fmt="mp3"]')
    snap("audio")
    for name in ["perfil", "fila", "historico", "config"]:
        click(f'[data-screen="{name}"]')
        snap(name)
    for i, name in enumerate(["geral", "downloads", "fontes", "avancado"]):
        js(f"all('.tab-btn')[{i}].click()")
        snap(name)

    click('[data-screen="video"]')
    view.showMaximized()
    snap("video-max")
    view.showNormal()
    view.resize(980, 680)
    pause(250)
    assert js("return !!video.thumb")
    for i, f in enumerate(("mp4", "mp3", "m4a")):
        click(".custom-select-wrap button")
        click('[data-fmt="' + f + '"]')
        field("qualitySelect", "360p" if not i else "192")
        for mode in ("clean", "strip", "shuffle", "keep"):
            if not js("return !!video"):
                field("videoUrlInput", url + "/sample.mp4")
                click("#videoUrlInput+button")
                wait("video")
            field("privacyLevelSelect", mode)
            js("id('privacyLevelSelect').onchange()")
            field("videoFilename", f + "-" + mode)
            now = i == 2 and mode == "keep"
            click(
                "#screen-video .footer-actions "
                + (".btn-primary" if now else ".btn-secondary")
            )
            wait("!video && !id('videoUrlInput').value && !id('videoFilename').value")
    wait("id('screen-fila').classList.contains('active')")
    snap("fila-ativa")
    print("workers", sum(j["status"] == "running" for j in view.bridge.jobs))
    assert sum(j["status"] == "running" for j in view.bridge.jobs) <= 2
    click('[data-screen="perfil"]')
    field("profileUrl", url + "/perfil.xml")
    click("#profileUrl+button")
    wait("perfil && perfil.items.length===2")
    click("#pick")
    wait("cache.size===2")
    click(".tile")
    click("#applyPick")
    assert js("return indices.length===1")
    click("#clearPick")
    assert js("return indices.length===2")
    snap("posts-perfil")
    js("id('content').selectedIndex=1;filterProfile()")
    assert js("return indices.length===1")
    snap("posts")
    field("since", "2026-12-19")
    assert js("return indices.length===0&&id('profileAddQueueBtn').disabled")
    field("since", "")
    js("id('content').selectedIndex=0;id('order').selectedIndex=1;filterProfile()")
    field("limit", "1")
    assert js("return indices.length===1 && perfil.items[indices[0]].photo")
    field("limit", "")
    click(".seg-btn:nth-child(2)")
    wait("perfil && $('.highlight-item')")
    click(".highlight-item")
    assert js("return indices.length===1")
    snap("destaques")
    click("#profileAddQueueBtn")
    wait(
        "records.length>=13 || [...document.querySelectorAll('#queueList .row-sub')].some(e=>e.style.color)",
        160,
    )
    print("errors", [(j["name"], j["detail"]) for j in view.bridge.jobs])
    assert len(view.bridge.history) == 13
    click('[data-screen="historico"]')
    snap("historico-real")
    field("historySearch", "laboratorio")
    js("id('historyFilter').value='audio';historyRows()")
    assert js("return all('#records .list-row').length===8")
    field("historySearch", "")
    js("id('historyFilter').value='all';historyRows()")
    moved = Path(view.bridge.history[0]["path"])
    new = moved.with_name("movido" + moved.suffix)
    moved.rename(new)
    click('[data-screen="historico"]')
    wait("$('#records .status-err')")
    snap("movido")
    original = QFileDialog.getOpenFileName
    QFileDialog.getOpenFileName = lambda *a: (str(new), "")
    click("#records .list-row button")
    wait("records[0].exists")
    QFileDialog.getOpenFileName = original
    assert view.bridge.history[0]["path"] == str(new)
    click('[data-screen="config"]')
    js("all('.tab-btn')[2].click()")
    field("siteSearch", "pornhub")
    assert js(
        "return !sites['pornhub.com'] && all('#customSitesList .switch').length===1"
    )
    click("#customSitesList .switch")
    snap("opcionais")
    field("newSiteInput", "Midia.exemplo.org")
    click("#newSiteInput+button")
    wait("sites['midia.exemplo.org']")
    click("#customSitesList [aria-label='midia.exemplo.org']")
    js("all('.tab-btn')[0].click()")
    field("theme", "blue")
    click("#motion")
    click("#screen-config .footer-actions .btn-primary")
    wait("config.theme==='blue'")
    assert (
        not view.bridge.cfg["motion"]
        and not view.bridge.cfg["sites"]["midia.exemplo.org"]
    )
    view.close()
    view = Window(data)
    view.showMaximized()
    wait("typeof config!=='undefined' && config")
    snap("azul", 350)
    assert js(
        "return document.body.classList.contains('no-motion')&&records.length===13&&records[0].exists"
    )
    wait("!$('.app-body').inert")
    assert js("return config.sites['pornhub.com'] && !config.sites['x.com']")
    print("RESTART OK")
    click('[data-screen="perfil"]')
    (data / "http" / "empty.xml").write_text("<rss><channel/></rss>")
    field("profileUrl", url + "/empty.xml")
    click(".seg-btn:nth-child(2)")
    wait("$('#unavailableBox').innerText.includes('indisponíveis')")
    assert js("return id('profileAddQueueBtn').disabled")
    snap("indisponivel")
    original_info = probe(threading.Event(), data / "http" / "sample.mp4")
    (out / "original.json").write_text(
        json.dumps(original_info, ensure_ascii=False, indent=2).replace(
            json.dumps(str(data / "http" / "sample.mp4")), json.dumps("sample.mp4")
        ),
        "utf8",
    )
    checks = []
    for r in view.bridge.history:
        p = Path(r["path"])
        assert p.exists()
        if p.suffix == ".jpg":
            with Image.open(p) as im:
                assert not im.getexif()
            continue
        info = probe(threading.Event(), p)
        assert abs(float(info["format"]["duration"]) - 4) < 0.3
        assert streams(info, "audio")
        if p.suffix == ".mp4":
            assert streams(info, "video")[0]["height"] == 360
        else:
            assert (
                not streams(info, "video")
                and 150000 < int(streams(info, "audio")[0]["bit_rate"]) < 220000
            )
        checks.append(
            dict(
                title=r["title"],
                duration=info["format"]["duration"],
                streams=[
                    {
                        k: s.get(k)
                        for k in ("codec_name", "width", "height", "bit_rate", "tags")
                    }
                    for s in info["streams"]
                ],
                tags=info["format"].get("tags", {}),
            )
        )
    (out / "ffprobe.json").write_text(
        json.dumps(checks, ensure_ascii=False, indent=2), "utf8"
    )
    assert "http://" not in (data / "estado.json").read_text("utf8")
    click('[data-screen="video"]')
    field("videoUrlInput", url + "/sample.mp4")
    click("#videoUrlInput+button")
    wait("video")
    source = data / "http" / "sample.mp4"
    hold = source.rename(source.with_suffix(".bak"))
    field("videoFilename", "Retomar")
    click("#screen-video .footer-actions .btn-primary")
    wait("$('#queueList .row-sub')?.textContent.includes('404')")
    snap("falha")
    hold.rename(source)
    click("#queueList button")
    wait("records.length===14")
    assert len(list(data.rglob("Retomar*.mp4"))) == 1
    click('[data-screen="video"]')
    field("videoUrlInput", url + "/slow.mp4")
    assert js("return !video&&$('#screen-video .btn-primary').disabled")
    click("#videoUrlInput+button")
    wait("video", 90)
    for i in range(3):
        if i:
            field("videoUrlInput", url + "/slow.mp4")
            click("#videoUrlInput+button")
            wait("video")
        field("videoFilename", "Cancelar" + str(i))
        click("#screen-video .footer-actions .btn-secondary")
        wait("!video")
    click('[data-screen="fila"]')
    wait("all('#queueList .list-row').length===3")
    click("#queueList .list-row:last-child button")
    wait("all('#queueList .list-row').length===2")
    click("#queueList .list-row:first-child button")
    wait("$('#queueList').innerText.includes('Cancelado')")
    snap("cancelado")
    click("#queueList .list-row:last-child button")
    wait("all('#queueList .list-row').every(x=>x.innerText.includes('Cancelado'))")
    assert not list(data.rglob("Cancelar*.mp4"))
    print("CANCEL AND RETRY OK")

    for _ in range(2):
        click("#queueList .list-row:last-child button:last-child")
        pause(150)
    click('[data-screen="video"]')
    field("videoUrlInput", url + "/slow.mp4")
    click("#videoUrlInput+button")
    wait("video")
    field("videoFilename", "Pendente")
    click("#screen-video .footer-actions .btn-primary")
    wait("$('#queueList').innerText.includes('Recebendo')")
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMessageBox

    def confirm():
        dialog = app.activeModalWidget()
        dialog.button(QMessageBox.StandardButton.Yes).click()

    QTimer.singleShot(300, confirm)
    view.close()
    end = time.monotonic() + 12
    while view.isVisible() and time.monotonic() < end:
        pause(100)
    assert not view.isVisible()
    state = json.loads((data / "estado.json").read_text("utf8"))
    assert (
        len(state["history"]) == 14 and state["pending"][0]["status"] == "interrupted"
    )
    assert not list(data.rglob("Pendente*.mp4"))
    print("CLOSE OK")
    print("PASS", len(checks))


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(dir=Path("work").resolve()) as tmp,
        sample(Path(tmp) / "http") as url,
    ):
        data = Path(tmp)
        (data / "estado.json").write_text(
            json.dumps(dict(cfg=dict(DEFAULT, dest=str(data / "media")))), "utf8"
        )
        try:
            test(data, url)
        finally:
            view.bridge.closing = True
            view.close()
            pause(400)
