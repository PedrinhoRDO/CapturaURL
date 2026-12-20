"""Executar em processo separado com QT_SCALE_FACTOR=1.25."""

import json
import tempfile
import time
from pathlib import Path
import window as ui

out = Path("work/escala")
out.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=Path("work").resolve()) as tmp:
    folder = Path(tmp)
    state = {"cfg": dict(ui.DEFAULT, motion=False, dest=str(folder))}
    (folder / "estado.json").write_text(json.dumps(state), "utf8")
    ui.view = v = ui.Window(folder)
    v.showMaximized()
    ui.wait("typeof config!=='undefined' && config && !$('.app-body').inert")
    assert ui.js(
        "return !$('.demo-toolbar') && $('.win11-window').clientWidth===innerWidth && $('.win11-window').clientHeight===innerHeight"
    )
    print("DPR", v.devicePixelRatioF(), "max", v.width(), v.height())
    ui.click(".titlebar-btn:nth-child(2)")
    ui.pause(400)
    assert not v.isMaximized()
    v.resize(980, 680)
    ui.pause(250)
    for screen in ("video", "perfil", "config"):
        ui.click(f'[data-screen="{screen}"]')
        ui.pause(250)
        ok = ui.js("""return [...document.querySelectorAll('.screen.active .footer-actions button:not([hidden])')].every(b=>{
        const r=b.getBoundingClientRect();return r.bottom<=innerHeight&&r.right<=innerWidth&&r.width>0
        })&&document.documentElement.scrollWidth===innerWidth""")
        print(screen, v.width(), v.height(), ok)
        assert ok and v.grab().save(str(out / f"{screen}.png"))
    ui.click(".tab-btn:nth-child(3)")
    ui.pause(200)
    assert ui.js(
        "return id('cancelSettings').hidden && id('saveSettings').hidden && all('.sourceList').length===6"
    )
    assert v.grab().save(str(out / "listas.png"))
    ui.field("siteSearch", "russos")
    assert ui.js(
        "return all('.sourceList .switch').length===4 && id('saveSettings').hidden"
    )
    ui.click(".sourceList .switch")
    assert ui.js("return !id('cancelSettings').hidden && !id('saveSettings').hidden")
    assert v.grab().save(str(out / "alteracao.png"))
    ui.click(".sourceList .switch")
    assert ui.js("return id('cancelSettings').hidden && id('saveSettings').hidden")
    ui.field("siteSearch", "+18")
    assert ui.js("return all('.sourceList .switch').length===5")
    ui.click(".sourceList .switch")
    ui.click("#saveSettings")
    ui.wait("id('saveSettings').hidden && config.sites['pornhub.com']")
    ui.click(".tab-btn:first-child")
    ui.click("#motion")
    assert ui.js("return id('sidebarDirtyDot').classList.contains('visible')")
    ui.click("#screen-config .footer-actions .btn-secondary")
    assert ui.js(
        "return !id('sidebarDirtyDot').classList.contains('visible') && document.body.classList.contains('no-motion')"
    )
    ui.click("#screen-config .footer-actions .btn-ghost")
    assert ui.js("return id('sidebarDirtyDot').classList.contains('visible')")
    ui.click("#screen-config .footer-actions .btn-secondary")
    assert ui.js("return id('cancelSettings').hidden && id('saveSettings').hidden")
    ui.click(".titlebar-btn:nth-child(2)")
    ui.pause(300)
    assert v.isMaximized()
    ui.click(".titlebar-btn:first-child")
    ui.pause(300)
    assert v.isMinimized()
    v.showNormal()
    ui.pause(300)
    v.page().runJavaScript("document.querySelector('.titlebar-btn.close').click()")
    ui.pause(300)
    assert not v.isVisible()
    print("WINDOW OK")
