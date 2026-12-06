# Browsertest für den familyOS-Einstieg (Vertrag familyos-v1). Aufruf: python3 tools/familyos-einstieg-test.py
# Braucht: pip install playwright && playwright install chromium
import asyncio, json, subprocess, sys, time
from playwright.async_api import async_playwright
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Repo-Wurzel
srv = subprocess.Popen([sys.executable, "-m", "http.server", "8765", "--bind", "127.0.0.1"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
BASE = "http://127.0.0.1:8765/index.html"
TID = "2d43a6b4-680a-4a7b-8e6d-7f7c626bbcfa"
results = []
def ok(name, cond, info=""): results.append((name, bool(cond), info)); print(("PASS " if cond else "FAIL ") + name, info)

async def visible_screen(page):
    return await page.evaluate("() => [...document.querySelectorAll('[id^=s-]')].filter(e => !e.hidden).map(e => e.id).join(',')")

async def onboard(page):
    """Drives the real first-start flow (Neu anfangen → Name/Möwe → PIN später → Unit 1 → Fertig)."""
    for _ in range(8):
        acts = await page.evaluate("() => [...document.querySelectorAll('[data-act]')].filter(e => e.offsetParent).map(e => e.dataset.act)")
        for i in await page.evaluate("() => [...document.querySelectorAll('input')].filter(e => e.offsetParent && e.id && e.id !== 'mwPin').map(e => e.id)"):
            await page.fill('#' + i, 'Test')
        nxt = next((a for a in ["mwGo", "suSkip", "suDone", "suNext"] if a in acts), None)
        if not nxt: return
        await page.click(f'[data-act="{nxt}"] >> nth=0'); await page.wait_for_timeout(600)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"])
        # 1) existing learner: seed state via a first normal visit, then onboarding-free state
        ctx = await b.new_context(viewport={"width": 390, "height": 844})
        page = await ctx.new_page()
        errors = []; page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(BASE); await page.wait_for_timeout(800)
        await onboard(page)
        # a bit of progress, written the way the app stores it
        await page.evaluate("() => { const s = JSON.parse(localStorage.getItem('wortgalaxie-v2')); s.xp = 123; localStorage.setItem('wortgalaxie-v2', JSON.stringify(s)); }")
        await page.goto("about:blank"); await page.goto(BASE + f"#familyos-v1?mode=flashcards&lesson=u1&return=%2Fexplore%2Fschule%3Faufgabe%3D{TID}"); await page.wait_for_timeout(1200)
        scr = await visible_screen(page)
        ok("Vokabeln, gültige Lektion → Karteikarten", "s-cards" in scr, scr)
        back = await page.evaluate("() => document.getElementById('fos-back')?.href")
        ok("Rückweg zeigt auf die familyOS-Aufgabe", back == f"https://familienplaner-git-sprint1-familie-onboarding-katschi.vercel.app/explore/schule?aufgabe={TID}", back)
        ok("Fragment aus der Adresse entfernt", await page.evaluate("() => location.hash") == "")
        after = json.loads(await page.evaluate("() => localStorage.getItem('wortgalaxie-v2')"))
        ok("Lernstand bleibt erhalten", after.get("name") == "Test" and after.get("xp") == 123)
        # 2) stale lesson → selection (deck)
        await page.goto("about:blank"); await page.goto(BASE + "#familyos-v1?mode=flashcards&lesson=gibtsnicht&return=%2Fexplore"); await page.wait_for_timeout(1000)
        scr = await visible_screen(page); ok("Veraltete Lektion → Karteikarten-Auswahl", "s-deck" in scr, scr)
        # 3) lighthouse without a test → harbour/home; with a test → test training (mission)
        await page.goto("about:blank"); await page.goto(BASE + "#familyos-v1?mode=lighthouse&return=%2Fexplore"); await page.wait_for_timeout(1000)
        scr = await visible_screen(page); ok("Leuchtturm ohne eingetragenen Test → Hafen", any(x in scr for x in ["s-home", "s-scene"]), scr)
        await page.evaluate("() => { const s = JSON.parse(localStorage.getItem('wortgalaxie-v2')); const d = new Date(Date.now() + 3*864e5).toISOString().slice(0,10); s.test = {pl:'u1', date: d, start: new Date().toISOString().slice(0,10)}; localStorage.setItem('wortgalaxie-v2', JSON.stringify(s)); }")
        await page.goto("about:blank"); await page.goto(BASE + "#familyos-v1?mode=lighthouse&return=%2Fexplore"); await page.wait_for_timeout(1000)
        scr = await visible_screen(page); ok("Leuchtturm mit Test → Test-Training", "s-mission" in scr, scr)
        # 4) manipulated fragments
        for frag in ["#familyos-v1?mode=flashcards&return=https%3A%2F%2Fevil.example%2F", "#familyos-v1?mode=flashcards&return=%2F%2Fevil.example", "#familyos-v1?mode=flashcards&return=javascript%3Aalert(1)"]:
            await page.evaluate("() => sessionStorage.clear()")
            await page.goto("about:blank"); await page.goto(BASE + frag); await page.wait_for_timeout(800)
            href = await page.evaluate("() => document.getElementById('fos-back')?.href")
            ok(f"Manipuliert {frag[28:60]} → nur /explore", href == "https://familienplaner-git-sprint1-familie-onboarding-katschi.vercel.app/explore", href)
        await page.evaluate("() => sessionStorage.clear()")
        await page.goto("about:blank"); await page.goto(BASE + "#familyos-v1?mode=delete"); await page.wait_for_timeout(800)
        ok("Unbekannter Modus → normaler Start, kein Rückweg", await page.evaluate("() => !document.getElementById('fos-back')"))
        await page.goto("about:blank"); await page.goto(BASE + "#familyos-v1?mode=flashcards&evil=1"); await page.wait_for_timeout(800)
        ok("Unbekannter Schlüssel → normaler Start", await page.evaluate("() => !document.getElementById('fos-back')"))
        # already open: only the fragment changes (no reload)
        await page.goto("about:blank"); await page.goto(BASE); await page.wait_for_timeout(800)
        await page.evaluate("() => sessionStorage.clear()")
        await page.evaluate("() => { location.hash = '#familyos-v1?mode=flashcards&lesson=hal&return=%2Fexplore%2Fmissionen'; }"); await page.wait_for_timeout(900)
        scr = await visible_screen(page); ok("Schon offen, nur Fragment geändert → Karteikarten", "s-cards" in scr, scr)
        ok("…mit Rückweg zur Missionen-Übersicht", (await page.evaluate("() => document.getElementById('fos-back')?.href") or "").endswith("/explore/missionen"))
        # Rückweg zur familyOS-Adresse, von der das Kind kam – aber nie zu einer fremden
        for ref, want in [("https://familienplaner-git-feature-learning-coach-katschi.vercel.app/explore/lernen", "https://familienplaner-git-feature-learning-coach-katschi.vercel.app/explore"),
                          ("https://evil.example/x", "https://familienplaner-git-sprint1-familie-onboarding-katschi.vercel.app/explore"),
                          ("https://familienplaner.vercel.app.evil.example/", "https://familienplaner-git-sprint1-familie-onboarding-katschi.vercel.app/explore")]:
            await page.goto("about:blank"); await page.goto(BASE); await page.wait_for_timeout(300); await page.evaluate("() => sessionStorage.clear()")
            await page.goto("about:blank"); await page.goto(BASE + "#familyos-v1?mode=flashcards&lesson=hal&return=%2Fexplore", referer=ref); await page.wait_for_timeout(900)
            got = await page.evaluate("() => document.getElementById('fos-back')?.href")
            ok(f"Rückweg-Adresse bei Absender {ref[:40]}", got == want, got)
        ok("Keine Skriptfehler (Lernstand vorhanden)", not errors, "; ".join(errors[:3]))
        await ctx.close()
        # 5) first start: entry waits for onboarding
        ctx2 = await b.new_context(viewport={"width": 390, "height": 844}); p2 = await ctx2.new_page()
        err2 = []; p2.on("pageerror", lambda e: err2.append(str(e)))
        await p2.goto(BASE + "#familyos-v1?mode=flashcards&lesson=u1&return=%2Fexplore"); await p2.wait_for_timeout(1000)
        scr = await visible_screen(p2); ok("Erststart: noch keine Übung, Onboarding/Start zuerst", "s-cards" not in scr, scr)
        await onboard(p2); await p2.wait_for_timeout(800)
        scr = await visible_screen(p2); ok("Nach dem Onboarding: angeforderte Übung öffnet", "s-cards" in scr, scr)
        ok("Keine Skriptfehler (Erststart)", not err2, "; ".join(err2[:3]))
        await b.close()
    srv.terminate()
    print(f"\n{sum(1 for r in results if r[1])}/{len(results)} bestanden")
asyncio.run(main())
