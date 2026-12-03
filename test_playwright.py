#!/usr/bin/env python3
"""Headless browser checks for Rip Vault (iPhone viewport + desktop). Run: python3 test_playwright.py"""
import json, subprocess, sys, time, struct, zlib, base64, threading, http.server, socketserver, functools
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent
SHOTS = ROOT / "screens"; SHOTS.mkdir(exist_ok=True)
PORT = 8765
RESULTS = []

def check(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    if not cond: raise AssertionError(name + " " + str(extra))

def serve():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    h.log_message = lambda *a, **k: None
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", PORT), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv

def make_png(path):
    w = h = 60
    raw = b"".join(b"\x00" + bytes([200, 40, 40]) * w for _ in range(h))
    def chunk(t, d): c = struct.pack(">I", len(d)) + t + d; return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))

def num(s): return float(s.replace(",", "").strip())

def state(page): return page.evaluate("JSON.parse(localStorage.getItem('ripvault.v1'))")

def balance(page): return state(page)["balance"]

def card_under_pointer(page):
    return page.evaluate("""()=>{
      const stage=document.querySelector('.reel-stage');
      if(!stage)return null;
      const r=stage.getBoundingClientRect();
      const el=document.elementFromPoint(r.left+r.width/2, r.top+r.height/2);
      const slot=el&&el.closest('.reel-slot');
      return slot?slot.getAttribute('data-card-id'):null;
    }""")

def skip_reveal(page):
    page.wait_for_selector("[data-act=rv-skip]", timeout=5000)
    page.click("button.rv-skip", force=True)
    page.wait_for_selector("#rvact.show", timeout=4000)

def reveal(page, hold_check=None):
    skip_reveal(page)

def buy(page, tier_name):
    page.evaluate("location.hash='#/shop'")
    page.click(f"[data-tier]:has(h3:text-is('{tier_name}')) [data-act=open-tier]")
    page.click("[data-act=buy]")
    page.wait_for_selector(".reel-stage", timeout=5000)

def run(p, label, ctx_kwargs, mobile):
    print(f"\n=== {label} ===")
    try:
        browser = p.chromium.launch(headless=True, channel="chrome", args=["--disable-dev-shm-usage"])
    except Exception:
        browser = p.chromium.launch(headless=True, executable_path=p.chromium.executable_path, args=["--disable-dev-shm-usage"])
    ctx = browser.new_context(accept_downloads=True, **ctx_kwargs)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    URL = f"http://127.0.0.1:{PORT}/index.html"
    page.goto(URL)

    # --- banner + age gate
    check(f"{label}: demo banner visible", page.is_visible("#demo-banner") and "no real money" in page.inner_text("#demo-banner"))
    check(f"{label}: age gate shown", page.is_visible(".gate"))
    page.click("[data-act=age-no]")
    check(f"{label}: under-18 blocked", "Sorry" in page.inner_text(".gate") and not page.is_visible("[data-act=age-yes]"))
    page.reload()
    check(f"{label}: still blocked on reload (same session)", page.is_visible(".gate") and not page.is_visible("[data-act=age-yes]"))
    page.evaluate("sessionStorage.clear()"); page.reload()
    page.click("[data-act=age-yes]")
    check(f"{label}: gate dismissed after 18+ confirm", not page.is_visible(".gate"))
    page.reload()
    check(f"{label}: age confirm remembered", not page.is_visible(".gate"))
    check(f"{label}: banner still visible after gate", page.is_visible("#demo-banner"))

    # --- shop, odds, EV
    tiles = page.locator("[data-tier]")
    check(f"{label}: 7 pack tiers", tiles.count() == 7)
    check(f"{label}: every tier shows rarity odds + EV", all(("Expected value" in tiles.nth(i).inner_text() and "%" in tiles.nth(i).inner_text()) for i in range(7)))
    stats = page.evaluate("S.tiers.map(t=>{const s=statsFor(t);return [t.name,t.price,s.ev,s.odds.reduce((a,o)=>a+o.p,0),s.odds.length]})")
    for name, price, ev, tot, n in stats:
        check(f"{label}: {name} odds sum to 100% and EV≈90% of price ({ev:.2f}/{price})", abs(tot - 1) < 1e-9 and 0.85 < ev / price < 0.95 and n >= 6)
    check(f"{label}: 41 seed cards", page.evaluate("S.cards.length") == 41)
    page.screenshot(path=str(SHOTS / f"{label}-1-shop.png"))
    page.click("[data-tier]:has(h3:text-is('Grove')) [data-act=open-tier]")
    check(f"{label}: odds table in pack modal", page.locator(".modal table.odds tbody tr").count() >= 6)
    page.wait_for_timeout(500)
    page.screenshot(path=str(SHOTS / f"{label}-2-odds.png"))
    page.click(".modal [data-act=close]")

    # --- buy + full reel spin + sell back
    b0 = balance(page)
    page.click("[data-tier]:has(h3:text-is('Spark')) [data-act=open-tier]")
    page.click("[data-act=buy]")
    page.wait_for_selector(".reel-stage[data-spinning]")
    check(f"{label}: pack price deducted", abs(balance(page) - (b0 - 5)) < 1e-9)
    nslots = page.evaluate("document.querySelectorAll('.reel-slot').length")
    check(f"{label}: reel has 40–60 cards", 40 <= nslots <= 60, str(nslots))
    if label == "iphone":
        page.wait_for_timeout(1200)
        page.screenshot(path=str(SHOTS / "iphone-reel-spin.png"))
        page.screenshot(path=str(SHOTS / f"{label}-3-pack.png"))
    else:
        page.screenshot(path=str(SHOTS / f"{label}-3-pack.png"))
    page.wait_for_selector("#rvact.show", timeout=10000)
    item = state(page)["inv"][0]
    pulled = page.evaluate("rv && rv.item && rv.item.cardId")
    under = card_under_pointer(page)
    winner = page.evaluate("document.querySelector('.reel-slot.winner') && document.querySelector('.reel-slot.winner').getAttribute('data-card-id')")
    check(f"{label}: reel lands on the drawn card", pulled == item["cardId"] and under == item["cardId"] and winner == item["cardId"], f"inv={item['cardId']} rv={pulled} pointer={under} winner={winner}")
    check(f"{label}: card revealed and held", page.is_visible(".reel-slot.winner .tcard") and item["status"] == "held")
    check(f"{label}: AWEDAMN! does not appear for a common-tier pull", item["rarity"] not in ("epic","legendary") and page.locator("#awedamn").count()==0, item["rarity"])
    if label == "iphone":
        page.screenshot(path=str(SHOTS / "iphone-reel-landed.png"))
    page.screenshot(path=str(SHOTS / f"{label}-4-reveal.png"))
    page.click("[data-act=rv-sell]")
    page.wait_for_selector(".rv-result")
    st = state(page)
    exp = round(item["value"] * 0.8, 2)
    check(f"{label}: sell back credits 80% ({exp})", st["inv"][0]["status"] == "sold" and abs(st["balance"] - round(b0 - 5 + exp, 2)) < 0.005, str(st["balance"]))
    page.click("[data-act=rv-close]")

    # --- ship
    b1 = balance(page)
    buy(page, "Pebble"); reveal(page)
    page.click("[data-act=rv-ship]")
    for k, v in dict(name="Michael Test", line1="1 Demo St", city="Reno", state="NV", zip="89501").items():
        page.fill(f".modal input[name={k}]", v)
    page.click(".modal form[data-form=address] button")
    page.wait_for_selector(".rv-result")
    st = state(page)
    check(f"{label}: ship requested + address saved locally", st["inv"][0]["status"] == "ship_requested" and st["address"]["city"] == "Reno")
    page.click("[data-act=rv-close]")
    page.evaluate("location.hash='#/cards'"); page.click("[data-tab=ship]")
    check(f"{label}: shipping tab shows Requested", "Requested" in page.inner_text(".ship-status"))

    # --- hold + expiry
    buy(page, "Pebble"); reveal(page)
    page.click("[data-act=rv-hold]"); page.wait_for_selector(".rv-result"); page.click("[data-act=rv-close]")
    page.evaluate("location.hash='#/cards'")
    page.click("[data-tab=held]")
    check(f"{label}: held card shows 72h countdown", page.locator("[data-until]").count() >= 1 and "71h" in page.inner_text("[data-until]"))
    page.screenshot(path=str(SHOTS / f"{label}-5-inventory.png"))
    held_uid = [i for i in state(page)["inv"] if i["status"] == "held"][0]["uid"]
    bal_before = balance(page)
    page.evaluate("""()=>{const s=JSON.parse(localStorage.getItem('ripvault.v1'));s.inv.forEach(i=>{if(i.status==='held')i.heldUntil=Date.now()-1000});localStorage.setItem('ripvault.v1',JSON.stringify(s))}""")
    page.reload()
    st = state(page); it = [i for i in st["inv"] if i["uid"] == held_uid][0]
    check(f"{label}: expired hold auto-sold on load", it["status"] == "sold" and it["soldAuto"] and st["balance"] > bal_before)
    check(f"{label}: auto sell-back in history", any(x["type"] == "auto_sellback" for x in st["tx"]))

    # --- wallet add/withdraw
    page.evaluate("location.hash='#/wallet'")
    b = balance(page)
    page.click("[data-act=add-coins] >> nth=0"); page.click("[data-act=quick-coins][data-n='500']")
    check(f"{label}: simulated add coins", abs(balance(page) - (b + 500)) < 0.005)
    page.click("button[data-act=withdraw]"); page.fill(".modal input[name=amount]", "50"); page.click(".modal form button")
    check(f"{label}: simulated withdraw", abs(balance(page) - (b + 450)) < 0.005 and "simulated" in state(page)["tx"][0]["label"].lower())
    page.screenshot(path=str(SHOTS / f"{label}-6-wallet.png"))

    # --- feed + leaderboard
    page.evaluate("location.hash='#/live'")
    check(f"{label}: feed + leaderboard show 'You' pulls & samples", page.locator("#recent .feed-item").count() >= 5 and page.locator("#leaders .feed-item").count() == 10 and "sample" in page.inner_text("#leaders"))
    check(f"{label}: leaderboard sorted desc", page.evaluate("[...S.pulls].sort((a,b)=>b.value-a.value)[0].name") == "Void Empress" and "Void Empress" in page.inner_text("#leaders .feed-item"))

    # --- admin
    page.evaluate("location.hash='#/admin'")
    check(f"{label}: admin gated + 'not secure' label", "Not secure" in page.inner_text("#app") and page.is_visible("input[name=pin]"))
    page.fill("input[name=pin]", "0000"); page.click("form[data-form=admin-login] button")
    check(f"{label}: wrong PIN rejected", page.is_visible("input[name=pin]"))
    page.fill("input[name=pin]", "1234"); page.click("form[data-form=admin-login] button")
    page.wait_for_selector("#cardtable")
    # edit card
    page.click("tr[data-card='c_seed1'] [data-act=card-edit]")
    page.fill(".modal input[name=value]", "7.77"); page.fill(".modal input[name=qty]", "3")
    page.click(".modal form button.primary")
    c1 = page.evaluate("S.cards.find(c=>c.id==='c_seed1')")
    check(f"{label}: admin edit card", c1["value"] == 7.77 and c1["qty"] == 3 and "7.77" in page.inner_text("tr[data-card='c_seed1']"))
    # add card with photo
    png = ROOT / "screens" / "_test_photo.png"; make_png(png)
    page.click("[data-act=card-edit][data-id='']")
    page.fill(".modal input[name=name]", "Test Slab Alpha"); page.fill(".modal input[name=value]", "42"); page.fill(".modal input[name=qty]", "2")
    page.set_input_files(".modal input[name=photofile]", str(png))
    page.wait_for_selector("#photoprev img")
    page.click(".modal form button.primary")
    added = page.evaluate("S.cards.find(c=>c.name==='Test Slab Alpha')")
    check(f"{label}: admin add card with photo (data URL)", added and added["photo"].startswith("data:image/jpeg;base64,") and added["qty"] == 2)
    png.unlink()
    # build pack: single legendary
    page.click("[data-act=admin-tab][data-tab=packs]")
    check(f"{label}: admin shows RTP / house edge", "house edge" in page.inner_text("#tiertable").lower() and "%" in page.inner_text("#tiertable"))
    page.click("[data-act=tier-edit][data-id='']")
    page.fill(".modal input[name=name]", "Test Vault"); page.fill(".modal input[name=price]", "1")
    page.select_option("#pooladd", label=page.evaluate("(()=>{const c=S.cards.find(c=>c.name==='Void Empress');return c.name+' '+gradeLabel(c)+' ('+fmt(c.value)+')'})()"))
    page.click(".modal [data-act=pool-add]")
    page.fill(".modal input[data-w='0']", "1")
    check(f"{label}: pack builder shows live RTP stats", "RTP" in page.inner_text("#poolstats"))
    page.click(".modal form button.primary")
    tv = page.evaluate("S.tiers.find(t=>t.name==='Test Vault')")
    check(f"{label}: admin built pack with odds", tv and len(tv["pool"]) == 1)
    # buy Test Vault -> guaranteed legendary, confetti, stock drops to 0
    page.evaluate("location.hash='#/shop'")
    page.click("[data-tier]:has(h3:text-is('Test Vault')) [data-act=open-tier]"); page.click("[data-act=buy]")
    skip_reveal(page)
    page.wait_for_selector("#awedamn", timeout=2000)
    got = state(page)["inv"][0]
    check(f"{label}: weighted draw gave the (≈100%) legendary", got["name"] == "Void Empress" and got["rarity"] == "legendary")
    check(f"{label}: AWEDAMN! appears for a legendary Skip", page.is_visible("#awedamn") and "AWEDAMN!" in page.inner_text("#awedamn") and "awedamn-legendary" in (page.get_attribute("#awedamn","class") or ""))
    if label == "iphone":
        page.evaluate("document.querySelectorAll('#toast .toast').forEach(t=>t.remove())")
        page.wait_for_timeout(280)
        page.screenshot(path=str(SHOTS / "iphone-awedamn.png"))
    page.wait_for_timeout(200)
    nonblank = page.evaluate("""()=>{const c=document.getElementById('confetti');const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i]>0)n++;return n}""")
    check(f"{label}: confetti drawn for legendary", nonblank > 200, str(nonblank))
    check(f"{label}: stock decremented on pull", page.evaluate("S.cards.find(c=>c.name==='Void Empress').qty") == 0)
    page.screenshot(path=str(SHOTS / f"{label}-7-legendary.png"))
    page.wait_for_selector("#awedamn", state="detached", timeout=4500)
    check(f"{label}: AWEDAMN! removes itself", page.locator("#awedamn").count()==0)
    # buttons must be clickable after the burst fades (pointer-events)
    page.click("[data-act=rv-hold]"); page.click("[data-act=rv-close]")
    # sold-out behaviour: Void Empress stock is now 0 -> pack unbuyable
    page.evaluate("render()")
    check(f"{label}: tier with no stock can't be bought", page.is_disabled("[data-tier]:has(h3:text-is('Test Vault')) [data-act=open-tier]") and "Sold out" in page.inner_text("[data-tier]:has(h3:text-is('Test Vault'))"))
    r = page.evaluate("Backend.purchasePack(S.tiers.find(t=>t.name==='Test Vault').id).then(()=>'bought',e=>e.message)")
    check(f"{label}: backend refuses sold-out pack", "sold out" in r.lower())
    # shipments
    page.evaluate("location.hash='#/admin'"); page.click("[data-act=admin-tab][data-tab=ship]")
    page.click("[data-act=mark-shipped]"); page.fill(".modal input[name=tracking]", "DEMO123"); page.click(".modal form button.primary")
    check(f"{label}: admin marks shipment shipped", any(i["status"] == "shipped" and i["ship"]["tracking"] == "DEMO123" for i in state(page)["inv"]))
    page.screenshot(path=str(SHOTS / f"{label}-8-admin.png"))
    # settings: change sell-back
    page.click("[data-act=admin-tab][data-tab=settings]")
    page.fill("input[name=sellbackPct]", "50"); page.click("form[data-form=settings] button.primary")
    check(f"{label}: admin changes sell-back %", state(page)["settings"]["sellbackPct"] == 50)
    page.fill("input[name=sellbackPct]", "80"); page.click("form[data-form=settings] button.primary")
    check(f"{label}: default big-win multiple is 2", abs(state(page)["settings"].get("bigWinMult", 2) - 2) < 1e-9)
    page.fill("input[name=bigWinMult]", "2"); page.click("form[data-form=settings] button.primary")

    # --- value borders: loss (white), small win (green), big win (gold) vs pack price
    page.evaluate("""()=>{
      const rows=[['Border Loss',10,'Pebble Finch'],['Border Gain',20,'Lumen Moth'],['Border Hit',50,'Ember Drake']];
      rows.forEach(([name,price,cn])=>{
        const c=S.cards.find(x=>x.name===cn); if(c.qty<1)c.qty=2;
        S.tiers=S.tiers.filter(t=>t.name!==name);
        S.tiers.push({id:'t_b_'+name.replace(/\s/g,'_'),name,price,hue:40,pool:[{cardId:c.id,weight:1}]});
      });
      if(S.balance<200){S.balance=round2(S.balance+200);save()}else save();
    }""")
    cases=[("Border Loss","loss","Pebble Finch",10),("Border Gain","win","Lumen Moth",20),("Border Hit","big","Ember Drake",50)]
    for pack,tier,cname,price in cases:
        page.evaluate("location.hash='#/shop'")
        page.click(f"[data-tier]:has(h3:text-is('{pack}')) [data-act=open-tier]"); page.click("[data-act=buy]")
        skip_reveal(page)
        got=state(page)["inv"][0]
        landed=page.evaluate("document.querySelector('.reel-slot.winner .tcard') && document.querySelector('.reel-slot.winner .tcard').getAttribute('data-value-tier')")
        kind=page.evaluate("valueKind(S.inv[0])")
        check(f"{label}: landed {pack} border is {tier}", got["name"]==cname and got["price"]==price and landed==tier==kind, f"name={got.get('name')} price={got.get('price')} val={got.get('value')} tier={landed} kind={kind}")
        page.click("[data-act=rv-hold]"); page.click("[data-act=rv-close]")
    page.evaluate("location.hash='#/cards'"); page.click("[data-tab=held]")
    for pack,tier,cname,price in cases:
        sel=f".invitem:has(.tc-name:text-is('{cname}')) .tcard"
        check(f"{label}: My Cards {cname} border is {tier}", page.locator(sel).get_attribute("data-value-tier")==tier)
    # threshold is adjustable: Ember Drake 220 / pack 50 is 4.4×, so 5× makes it a small win
    page.evaluate("location.hash='#/admin'"); page.click("[data-act=admin-tab][data-tab=settings]")
    page.fill("input[name=bigWinMult]", "5"); page.click("form[data-form=settings] button.primary")
    page.evaluate("location.hash='#/cards'"); page.click("[data-tab=held]")
    check(f"{label}: raising the big-win multiple to 5× turns the 4.4× hit green", page.locator(".invitem:has(.tc-name:text-is('Ember Drake')) .tcard").get_attribute("data-value-tier")=="win")
    page.evaluate("location.hash='#/admin'"); page.click("[data-act=admin-tab][data-tab=settings]")
    page.fill("input[name=bigWinMult]", "2"); page.click("form[data-form=settings] button.primary")
    page.evaluate("location.hash='#/cards'"); page.click("[data-tab=held]")
    check(f"{label}: restoring 2× returns the gold big-win border", page.locator(".invitem:has(.tc-name:text-is('Ember Drake')) .tcard").get_attribute("data-value-tier")=="big")

    # --- export / import
    page.evaluate("location.hash='#/admin'")
    page.click("[data-act=admin-tab][data-tab=data]")
    with page.expect_download() as dl:
        page.click("[data-act=export]")
    path = ROOT / f"_export_{label}.json"; dl.value.save_as(str(path))
    exported = json.loads(path.read_text())
    check(f"{label}: export has cards/tiers/inv", len(exported["cards"]) >= 42 and len(exported["tiers"]) >= 8 and exported["inv"])
    page.click("[data-act=admin-tab][data-tab=settings]"); page.click("[data-act=reset]"); page.click("[data-c='1']")
    check(f"{label}: reset restores demo seed", len(state(page)["cards"]) == 41 and balance(page) == 100)
    page.click("[data-act=admin-tab][data-tab=data]")
    page.set_input_files("#importfile", str(path))
    page.click("[data-c='1']")
    st = state(page)
    check(f"{label}: import restores everything", len(st["cards"]) == len(exported["cards"]) and st["balance"] == exported["balance"] and len(st["inv"]) == len(exported["inv"]) and any(c["photo"] for c in st["cards"]))
    bad = ROOT / "_bad.json"; bad.write_text('{"nope":1}')
    page.set_input_files("#importfile", str(bad))
    page.wait_for_selector(".toast.err")
    check(f"{label}: bad import rejected, data intact", len(state(page)["cards"]) == len(exported["cards"]))
    path.unlink(); bad.unlink()

    # --- skip jumps straight to the landed card
    page.evaluate("if(window.rv){document.querySelector('[data-act=rv-close]')?.click()}")
    t0 = time.time()
    buy(page, "Pebble")
    skip_reveal(page)
    elapsed = time.time() - t0
    item = state(page)["inv"][0]
    under = card_under_pointer(page)
    check(f"{label}: skip lands on the drawn card quickly", under == item["cardId"] and page.is_visible("#rvact.show") and elapsed < 3, f"under={under} id={item['cardId']} t={elapsed:.2f}")
    check(f"{label}: AWEDAMN! does not appear on a Pebble skip", item["rarity"] not in ("epic","legendary") and page.locator("#awedamn").count()==0, item["rarity"])
    # Epic path (synthetic show, same helper the real land uses) + tap-to-dismiss
    page.evaluate("showAwedamn('epic')")
    page.wait_for_selector("#awedamn.awedamn-epic")
    check(f"{label}: AWEDAMN! appears for epic", "AWEDAMN!" in page.inner_text("#awedamn") and "awedamn-epic" in (page.get_attribute("#awedamn","class") or ""))
    page.click("#awedamn", force=True)
    page.wait_for_selector("#awedamn", state="detached", timeout=2000)
    check(f"{label}: tapping AWEDAMN! dismisses it early", page.locator("#awedamn").count()==0)
    page.click("[data-act=rv-hold]")  # buttons still work
    page.click("[data-act=rv-close]")

    # --- reduced motion: short reel, still lands on the drawn card
    page.emulate_media(reduced_motion="reduce")
    t0 = time.time()
    buy(page, "Pebble")
    page.wait_for_selector("#rvact.show", timeout=2500)
    elapsed = time.time() - t0
    item = state(page)["inv"][0]
    under = card_under_pointer(page)
    check(f"{label}: reduced-motion lands on the drawn card quickly", under == item["cardId"] and elapsed < 2.5, f"under={under} id={item['cardId']} t={elapsed:.2f}")
    page.click("[data-act=rv-close]")
    page.emulate_media(reduced_motion="no-preference")

    # --- layout sanity (no horizontal overflow)
    for r in ("shop", "cards", "live", "wallet", "admin"):
        page.evaluate(f"location.hash='#/{r}'")
        ov = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        check(f"{label}: no horizontal overflow on #{r}", ov <= 1, str(ov))
    page.evaluate("location.hash='#/shop'")
    page.screenshot(path=str(SHOTS / f"{label}-9-final-shop.png"))

    check(f"{label}: no console errors/warnings", not errors, "; ".join(errors))
    browser.close()

def main():
    srv = serve()
    with sync_playwright() as p:
        iphone = dict(viewport={"width": 390, "height": 844}, device_scale_factor=3, is_mobile=True, has_touch=True,
                      user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
        run(p, "iphone", iphone, True)
        run(p, "desktop", dict(viewport={"width": 1280, "height": 800}), False)
    srv.shutdown()
    print(f"\n{sum(1 for _, ok in RESULTS if ok)}/{len(RESULTS)} checks passed")

if __name__ == "__main__":
    try: main()
    except Exception as e:
        print("TEST FAILED:", e); sys.exit(1)
