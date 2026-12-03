# Rip Vault — demo card-pack prototype

A working **prototype** of a "digital pack, physical card" website, built for Pokémon-style trading cards that you stock yourself.

> **DEMO MODE — no real money.** Everything runs on pretend "demo coins" inside your own browser. There is no payment processor, no server and no real prizes. Please read **[Going live](#going-live)** before you think about taking real money.

It is one file (`index.html`) plus this README. It works on iPhone Safari and on a desktop browser.

## What it does

1. **Pack tiers** — seven packs (1, 5, 25, 100, 250, 500 and 1,000 demo coins). Every pack shows its **posted odds**, **expected value** and rarity breakdown *before* you buy.
2. **Open a pack** — a card is drawn at random using weighted odds (`crypto.getRandomValues`). A slot-machine reel then spins a strip of cards and eases to a stop on the one you pulled, with a rarity glow, confetti, and a comic “AWEDAMN!” starburst for Epic and Legendary hits. The card’s border is white, green, or gold based on its market value against what you paid for the pack (gold at 2× by default; you can change that multiple in Admin → Settings). Tap **Skip** (or the reel) to jump to the result. A mute button in the corner turns the tick sounds off. If your phone is set to reduce motion, the spin is a short slide instead.
3. **Then choose:** **Sell back** (default 80% of the card's market value), **Request shipping** (address form, status *Requested* → *Shipped*), or **Hold** (72 hours, then it **auto sells back** the next time the page loads or while it is open).
4. **My cards** — what you are holding (with live countdown), shipments, and what you sold back.
5. **Wallet** — balance, transaction history, and a **simulated** "Add demo coins" and "Withdraw". Nothing is charged and nothing is paid out.
6. **Live pulls** — a recent-pulls feed and a biggest-pulls leaderboard. They are local to your browser. A few clearly marked `sample` entries are included so the page isn't empty.
7. **Age gate** — an 18+ confirmation before anything else (a button, not real verification).
8. **Admin** (PIN protected, not secure) — manage cards, packs and odds, see each pack's return and house edge, mark shipments shipped, and export/import everything as JSON.
9. **41 fictional demo cards** (e.g. "Ember Drake PSA 10") with generated art, so it works out of the box. Names, art, logo and branding are original. No Pokémon names, characters or images are used.

## How to use it

**Just look at it:** open `index.html` in a browser, or open the site's GitHub Pages address.

**On iPhone:** use the Pages address in Safari. (Opening the file from the Files app only previews it and won't run it.) Add it to your Home Screen from Safari's Share menu if you like.

**Playing:** tap *Shop*, tap a pack, read the odds, tap *Buy & open*, then tap the pack to rip it. You start with 100 demo coins. If you run low, go to *Wallet* → *Add demo coins*.

**Your data** is saved in your browser (`localStorage`) on that device only. Clearing site data, or using another browser or phone, starts you fresh. Use *Admin → Export / import* to back up or move it.

## Admin

Open the **Admin** tab. The default PIN is **`1234`** (change it under *Settings*).

> **The PIN is not security.** It only hides the screen. Anyone can open the browser's developer tools or the page source and read or change everything, including the PIN. It is there for convenience while you set things up.

| Tab | What you can do |
|---|---|
| **Cards** | Add, edit, delete cards: name, grader, grade, rarity, market value, **quantity in stock**, and an optional **photo** of your own card (shrunk and saved inside the browser). |
| **Pack tiers** | Create or edit packs: name, price, which cards are in the pool, and each card's **weight**. Weights are relative — odds = a card's weight ÷ the total weight of cards *in stock*. A live panel shows **expected value, RTP and house edge** as you type. |
| **Shipments** | See shipping requests with the address, then **Mark shipped** (optional tracking number). |
| **Settings** | Sell-back % (default 80), hold hours (default 72), the big-win gold-border multiple (default 2× pack price), whether sold-back cards return to stock (default yes), the PIN, and *Reset to demo seed*. |
| **Export / import** | Download everything as one JSON file, or load one back (it replaces what's on that device). Bad files are rejected. |

Things worth knowing:

- **Stock goes down when a card is pulled.** If a card sells out, it drops out of the pack and the remaining odds are recalculated. A pack with *no* cards in stock shows **Sold out** and can't be bought.
- **RTP (return to player)** = expected value of the card ÷ pack price. *RTP if sold back* multiplies by the sell-back %. **House edge** here = 1 − RTP if sold back (it ignores what the cards cost you, shipping and fees).
- The seeded packs are tuned to about 90% RTP before sell-back, so about 72% at the 80% sell-back rate.
- Your own inventory: replace the demo cards in *Admin → Cards* with your real ones (name, grade, value, photo, quantity), then rebuild the packs' pools and weights.

## Going live

**This is a prototype and a static website cannot safely run this business.** What would have to change:

- **Payments.** A static page can't safely take money. A live version needs a backend and a payment processor that *permits this category*. In the code, `Backend.createDeposit` and `Backend.requestWithdrawal` are the marked places where server calls would go. They currently only change a number in your browser. No payment processor is integrated, on purpose.
- **Tamper-proof odds.** Everything here runs in the visitor's browser, and anyone can edit browser code or stored data (balance, odds, which card they "drew"). Real odds need **server-side draws**, a **database** that owns balances and stock, and ideally an auditable way to show that draws are fair. `Backend.purchasePack` is where that would be replaced.
- **Accounts and checks.** Real logins (**auth**), real **age verification and KYC** (the 18+ button here is only a confirm box), fraud and abuse controls, and an admin area protected by real authentication instead of a PIN.
- **Legal sign-off.** Selling paid random-prize packs may be treated as gambling, a lottery or a sweepstakes depending on where you and your customers are. **Talk to a lawyer who knows your jurisdictions before taking real money.** That includes whether you can operate at all, what disclosures are required, and where you must block customers. This README is not legal advice and doesn't claim what any specific law says.
- **Operations.** Holding and insuring real cards, grading and authenticity, shipping and returns, taxes, customer support, and data privacy for the personal details you'd collect.

## Files

- `index.html` — the whole app (HTML, CSS, JavaScript). This is the file that is published.
- `README.md` — this file.
- `test_playwright.py` — the browser test (iPhone-sized and desktop). Run `python3 test_playwright.py` from this folder (needs Python Playwright and Chrome/Chromium). It also writes screenshots to a `screens/` folder.

## Publishing on GitHub Pages

In the repository: **Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: `main`, folder `/ (root)` → Save.** After a minute the site appears at `https://<your-username>.github.io/<repo-name>/`.

Note: GitHub Pages on the free plan needs a **public** repository. The code is therefore public; don't put anything private in it (the page stores everything locally, so there's nothing secret in the repo).

## Original work

Name, logo, pack and card artwork (generated SVG) and all card names are original and fictional, and any resemblance to real cards is coincidental. If you add photos, only add photos of cards you own. If you later use real trading-card names or images commercially, check the rights holders' trademark and copyright terms.
