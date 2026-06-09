# Kotodama 言霊 — Design Language (CLAUDE.md)

> Drop-in design system for the **Kotodama** admin engine (the KamiSama Grimoire).
> Aesthetic: **Rider-Waite-Smith tarot**, organised by the **four elements + aether**.
> Warm parchment paper, bold black linework, flat antique colour, gilded gold, and
> an **elegant classical type** voice — "classy witches." Day + Night themes.
> Stack target: Flask + Jinja + **Tailwind CSS** (per the project blueprint).
>
> **The big idea — elemental theming.** Every element (Earth/Air/Fire/Water/Aether)
> owns a colour ramp, an alchemical **sigil**, and a tarot suit. Put
> `data-element="fire"` on ANY container and everything inside rebinds its
> `--accent`, `--glow` and `--sigil`. Tarot lives in the **cards** and the **draw**
> animation; **buttons are sigils**; each vessel wears its affinity. The shell
> defaults to **aether** (the KamiSama violet).
>
> Two ways to consume this:
> 1. **Plain CSS** — ship `kotodama.css` and use the documented classes. No build step.
> 2. **Tailwind** — paste the `theme.extend` block into `tailwind.config.js`.
>
> Visual references: `Kotodama Design Language.html` (tokens + components) and
> `Kotodama Grimoire.html` (the admin screens assembled).

---

## 0 · Design principles

1. **Elements first.** The four elements + aether are the organising spine. Theme by `data-element`; never hard-code an element's hex when `var(--accent)` will do — that's what makes new designs drop in seamlessly.
2. **Parchment, not white.** Every surface is warm cream (Day) or deep indigo (Night). Pure `#fff` appears only inside a focused input.
3. **Ink is the linework.** Warm near-black does double duty as text *and* the signature borders — bold outline + inner keyline on cards, dialogs, tables; hairline ink elsewhere.
4. **Gold is precious.** Gilded gold is the ONE cross-element "create/confirm" action per view (Conjure, Begin the Ritual). Element accents carry everything else.
5. **Square and printed.** Radii stay small (3–4px). Letterpress plate, not glossy app.
6. **Tarot is the motion.** Records are *dealt* from a face-down deck and flip to reveal. Cards are the hero object.
7. **Sigils are the buttons.** A glyph + a mono command, framed in the element's ink, glowing on hover.
8. **Ritual voice, kanji seals.** Admin speaks in occult terms (Conjure, Banish, Inscribe Runes, KamiSama). Kanji + sigils are decorative — never required reading. Client-facing surfaces stay plain.
9. **Elegant, witchy type.** Marcellus (classical Roman caps) for display; Mulish for body; mono for runes. Refined, not gamer.

---

## 2 · Color tokens (the constants)

These don't change per element — paper, ink, gold and the status set.

### Paper — backgrounds (warm cream, light → deep)
| Token | Hex | Use |
|---|---|---|
| `paper-0` | `#F3E8CE` | Page / canvas background |
| `paper-1` | `#FAF3DF` | Card & panel faces (lift off the page) |
| `paper-2` | `#ECDDB8` | Raised bands: table head, sidebar, inset |
| `paper-3` | `#E2D0A6` | Hover / pressed / active inset |
| `paper-edge` | `#D8C390` | Deep parchment edge, gutters, scrollbar |

### Ink — text & linework (warm near-black → faint)
| Token | Hex | Use |
|---|---|---|
| `ink-0` | `#1C1813` | Primary text **and** bold black borders |
| `ink-1` | `#473F31` | Secondary text, table body |
| `ink-mid` | `#6E6047` | Muted text, captions, eyebrows |
| `ink-lo` | `#9A8A68` | Faint text, placeholders, disabled |
| `line` | `rgba(28,24,19,.20)` | Default hairline |
| `line-2` | `rgba(28,24,19,.38)` | Stronger hairline |
| `line-ink` | `#1C1813` | Full bold black border (cards, modals) |

### Accents — flat tarot color
| Token | Hex | Role |
|---|---|---|
| `gold` | `#E0AE39` | **Primary** · marigold sky · active · focus |
| `gold-soft` | `#EAC56E` | Lighter gold for fills & glints |
| `gold-deep` | `#B5871E` | Antique gilding · borders on gold/metal |
| `vermilion` | `#BF3B2C` | Danger · banish · emphasis |
| `vermilion-soft` | `#D9694F` | Vermilion hover/fill |
| `sky` | `#4C89AC` | Info · links |
| `sky-soft` | `#7FB0CB` | Sky fill |
| `teal` | `#327A64` | Success · cast · live |
| `teal-soft` | `#5FA98C` | Teal fill |
| `slate` | `#3E5871` | Secondary / night emphasis |

### Semantic roles
| Role | Token → Hex |
|---|---|
| Success / cast / live | `teal` `#327A64` |
| Warning / draft / pending | `warn` `#C2962B` |
| Danger / banish / destructive | `vermilion` `#BF3B2C` |
| Info | `sky` `#4C89AC` |

## 1 · Elemental system — the spine

Each element owns a 3-stop ramp (`deep / base / soft`), a `glow`, an alchemical **sigil**, and a tarot suit. Put `data-element="…"` on any container; everything inside rebinds these variables:

| When scoped, this rebinds | to the element's |
|---|---|
| `--accent` | base colour |
| `--accent-soft` / `--accent-deep` | lighter / darker stop |
| `--glow` | soft accent shadow |
| `--sigil` | alchemical glyph (drawn by `.sigil::before`) |

### Element ramps — Day
| Element | Suit · Kanji | deep | **base** (`--accent`) | soft | Sigil |
|---|---|---|---|---|---|
| 地 **Earth** | Pentacles · 地 | `#33602F` | `#4E8A4E` | `#7FB079` | 🜃 `U+1F703` |
| 風 **Air** | Swords · 風 | `#48637E` | `#6E8CA8` | `#A6BBD0` | 🜁 `U+1F701` |
| 火 **Fire** | Wands · 火 | `#8C2F1F` | `#C0432E` | `#E0805A` | 🜂 `U+1F702` |
| 水 **Water** | Cups · 水 | `#27566F` | `#3E7C9A` | `#6FAAC4` | 🜄 `U+1F704` |
| 空 **Aether** | Spirit · 空 | `#593A88` | `#7E5BB0` | `#A988D4` | 🜀 `U+1F700` |

### Element ramps — Night (lifted; `data-element` auto-follows)
| Element | deep | **base** | soft |
|---|---|---|---|
| Earth | `#4C8444` | `#6FAE5C` | `#9ED086` |
| Air | `#6A88A4` | `#93AEC8` | `#BFD2E4` |
| Fire | `#B5412C` | `#DD5B3F` | `#EE8A66` |
| Water | `#3C7593` | `#5BA0C4` | `#88C2DD` |
| Aether | `#7C57AE` | `#A079D6` | `#C2A8E8` |

**Affinity map (suggested, not enforced):** School→Air · Dojo→Fire · Gym→Earth · Retailer→Water · Producer→Fire · Base→Aether.

**Usage:**
```html
<!-- a whole vessel detail page themed to its element -->
<main data-element="fire"> … sigils, accents, glows all turn Fire … </main>
<!-- one badge themed independently -->
<span class="badge el" data-element="water"><i class="sigil"></i> Water</span>
```
The shell (no `data-element`) is **Aether**. Scopes nest freely — a Fire button inside an Aether page just works.

> RGB channels for alpha mixes: `gold 224,174,57` · `ink 28,24,19` · `vermilion 191,59,44` · `teal 50,122,100` · `sky 76,137,172`. The active accent is also exposed as `--accent-rgb`.

### Night palette — dark mode (Moon / Star / Tower)

Apply `data-palette="night"` on `<html>` to swap into the dark variant. Same hues, lifted for a dark ground; cream → deep indigo night sky, ink → bone, and the bold linework becomes steel-indigo so plates still read as framed. `kotodama.css` ships the full `[data-palette="night"]{…}` override block.

| Token | Day | Night |
|---|---|---|
| `paper-0` (page) | `#F3E8CE` | `#121521` |
| `paper-1` (cards) | `#FAF3DF` | `#1A1E2E` |
| `paper-2` (raised) | `#ECDDB8` | `#232839` |
| `paper-3` (hover) | `#E2D0A6` | `#2C3247` |
| `line-ink` (bold edge) | `#1C1813` | `#5A6178` |
| `ink-0` (text) | `#1C1813` | `#ECE3CE` |
| `ink-1` | `#473F31` | `#C6BEA9` |
| `ink-mid` | `#6E6047` | `#8C8674` |
| `ink-lo` | `#9A8A68` | `#615E50` |
| `gold` | `#E0AE39` | `#E6B948` |
| `gold-deep` | `#B5871E` | `#C49A2E` |
| `vermilion` | `#BF3B2C` | `#D9543F` |
| `sky` | `#4C89AC` | `#6FA8C9` |
| `teal` | `#327A64` | `#4FA083` |
| `slate` | `#3E5871` | `#6B86A6` |
| `warn` | `#C2962B` | `#D6A93C` |

Night RGB channels: `gold 230,185,72` · `ink 236,227,206` · `vermilion 217,84,63` · `teal 79,160,131` · `sky 111,168,201`.

Notes:
- **Gold buttons keep dark text in both themes** via the constant `--on-gold:#1F1A12` (used for `.btn-primary` text and the switch knob). Don't bind text-on-gold to `--ink-0` — it inverts in dark mode.
- The night ground replaces the letterpress grain with a faint **starfield** (`body::before`).
- Theme-toggle pattern (persisted): set `document.documentElement.dataset.palette = 'day' | 'night'` and store in `localStorage`. Default to `night` or honour `prefers-color-scheme`.
- A handful of literal colors are patched under night in `kotodama.css` (`.badge.draft`, `.toast.warn` icon, focused-input background). If you add components, prefer tokens over literals so they flip for free.

---

## 3 · Typography

| Family | Variable | Weights | Use |
|---|---|---|---|
| **Marcellus** | `--ff-display` | 400 (single) | Display, h1–h4, card titles, dialog titles, stat numbers |
| **Mulish** | `--ff-body` | 400–800 | Body, UI, tables, inputs |
| **JetBrains Mono** | `--ff-mono` | 400–600 | Eyebrows, labels, IDs, runes, button commands |
| **Zen Kaku Gothic New** | `--ff-kanji` | 400–900 | Kanji seals & accents |
| **Noto Sans Symbols 2** | `--ff-sigil` | 400 | Alchemical element sigils (U+1F700–U+1F704) |

> Direction: **elegant, witchy** — "classy witches." Marcellus is a classical
> Roman titling face (single weight); build hierarchy with **size, letter-spacing
> and the gild**, not faux-bold. Don't apply `font-weight:600+` to Marcellus.
> Mulish keeps body clean and refined; mono supplies the arcane-rune edge.

Google Fonts link:
```html
<link href="https://fonts.googleapis.com/css2?family=Marcellus&family=Mulish:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&family=Noto+Sans+Symbols+2&family=Zen+Kaku+Gothic+New:wght@400;500;700;900&display=swap" rel="stylesheet" />
```

### Scale
| Token / class | Size · line | Weight · spacing | Use |
|---|---|---|---|
| `.t-hero` | clamp(40–68px) · 1.02 | 400 · .005em | Page hero |
| `.t-h1` | 34px · 1.1 | 400 · .01em | Section title |
| `.t-h2` | 24px · 1.15 | 400 | Sub-section |
| `.t-h3` | 18px · 1.25 | 400 | Card / block title |
| body | 15px · 1.55 | 400 | Default (Mulish) |
| `.caption` | 13px · 1.5 | 400 · ink-mid | Supporting text |
| `.eyebrow` | 10.5px | 500 · .30em · UPPER · mono | Kicker above titles |
| `.label` | 10px | 500 · .22em · UPPER · mono | Field labels, meta |

**Gilding:** apply `.gild` to display text for the slow gold shimmer. Use sparingly — wordmark, one or two hero accents.

---

## 4 · Linework, radius, elevation

| Token | Value | Use |
|---|---|---|
| `--r-card` | `4px` | Cards, panels, dialogs, table wrap |
| `--r-control` | `3px` | Buttons, inputs, chips, badges |
| `--r-pill` | `999px` | Switch track |
| `--shadow-1` | `inset top-light, 0 2px 6px -3px rgba(60,45,18,.35)` | Soft panels |
| `--shadow-2` | `inset top-light, 0 14px 30px -18px rgba(60,45,18,.50)` | Cards |
| `--shadow-modal` | `inset top-light, 0 40px 80px -30px rgba(40,28,8,.65)` | Dialogs |
| `--glow-gold` | gold ring + soft gold cast | Focus / gilded emphasis |

**Border weights:** cards 1.5px ink · dialogs 2px ink · inputs 1.5px (`line-2` → ink on hover) · table wrap 1.5px ink · hairlines use `line` / `line-2`.

**Surface classes:** `.panel` (hairline soft) · `.inked` (bold black plate) · `.inked.framed` (adds inner keyline) · add four `.corner.tl/.tr/.bl/.br` spans for the lozenge flourish. Dividers: `.rule`, `.rule.node` (center lozenge), `.rule.ink`.

Spacing scale (4pt): `--s-1 4` `--s-2 8` `--s-3 12` `--s-4 16` `--s-5 24` `--s-6 32` `--s-7 48` `--s-8 64`.

---

## 5 · Components (class reference)

All classes ship in `kotodama.css`. The **elemental layer** (sigils, sigil-buttons, deck) reads `--accent`/`--glow`/`--sigil`, so everything recolors inside a `data-element` scope.

### Sigils & sigil-buttons  ★ the button language
```html
<i class="sigil"></i>                       <!-- draws the scope's alchemical mark -->
<button class="btn sigil-btn">Inscribe Runes</button>      <!-- glyph + command, accent ink -->
<button class="btn sigil-btn" data-element="fire">Conjure</button>
<button class="seal-btn" data-element="water"></button>     <!-- circular icon-only seal -->
<button class="btn btn-el" data-element="earth">Attune</button>  <!-- accent-filled CTA -->
<button class="btn btn-primary">✦ Begin the Ritual</button>      <!-- the ONE gold action -->
<button class="btn btn-danger">Banish</button>
```
- `.sigil-btn` = default ritual button: leading `--sigil` glyph, accent border, glow + sigil-rotate on hover. Recolors per `data-element`.
- `.seal-btn` = round sigil seal with a dashed summoning ring that turns on hover (`.lg` for large). Icon-only triggers.
- `.btn-el` = filled accent CTA ("Attune"). `.btn-primary` = gilded gold, reserved for create/confirm.

### Tarot cards & the draw  ★ the hero object + motion
```html
<article class="tcard elemental el-ground el-texture interactive" data-element="fire">
  <div class="frame"></div>                  <!-- inner keyline (accent-tinted) -->
  <div class="el-watermark"></div>           <!-- giant corner sigil -->
  <div class="tcard-body"> … badge, seal/kanji, title, caption … </div>
  <div class="tcard-name"><span class="tcard-num">VII</span> Wands</div>  <!-- suit + numeral -->
</article>
```
- `.elemental` wires the frame, title band, numeral and hover-glow to the scope's accent. `.el-ground` adds a faint accent corner-wash; `.el-texture` adds the element's matter pattern (gems / clouds / embers / ripples).
- **The draw:** a face-down `.deck` of stacked `.card-back`s; deal a card with `.dealt` (uses `@keyframes dealOut`) and flip it via `.flip` / `.flip.down` (toggle the `down` class to reveal). See the script in `Kotodama Design Language.html` §Tarot for a copy-paste dealer.
- `.draw-stagger` on a list deals all children in.

### Stat cards (dashboard)
```html
<div class="stat" data-element="earth">
  <div class="stat-eyebrow"><i class="sigil"></i> Total Vessels</div>
  <div class="stat-num">5</div><span class="stat-sig"></span>
</div>
```
- Accent figure (Marcellus), faint corner sigil. Theme each by element.

### Forms & inputs
```html
<div class="field"><label>Vessel Name</label><input type="text" /></div>
<div class="field rune"><label>Subdomain</label><input type="text" /></div>   <!-- mono value -->
<div class="field err"><label>…</label><input /><div class="hint">error msg</div></div>
```
- 1.5px ink edge; hover → full ink; focus → gold ring on white. `.rune` = mono value for IDs/secrets. `.err` turns edge + hint vermilion.

### Tables / data lists
```html
<div class="table-wrap"><table class="kt"><thead>…</thead><tbody>…</tbody></table></div>
```
- Mono uppercase heads on `paper-2` with a 1.5px ink underline. Rows hover to faint gold. Figures: `<td class="num">` for tabular, right-aligned. Element badges in the affinity column.

### Cast / Dispel toggles
```html
<div class="cast on"><span class="flame">🔥svg</span>
  <div class="cast-meta"><span class="cast-title">Wealth Tapestry</span>
  <span class="cast-state">Cast · active</span></div></div>
<div class="cast on locked">…</div>     <!-- core feature, always on -->
<span class="switch on"></span>          <!-- compact row variant -->
```
- A flame **lights** when cast, **snuffs** when dispelled. `.locked` for core functions. State label turns teal when on.

### Badges & status dots
```html
<span class="badge live"><span class="dot live"></span>Attuned</span>
<span class="badge banished">…</span> <span class="badge dormant">…</span>
<span class="badge kami">⛤ KamiSama</span>
<span class="badge el" data-element="fire"><i class="sigil"></i> Fire</span>   <!-- elemental -->
```
- Status: `live`=teal · `draft`=gold · `banished`=vermilion · `dormant`=ink · `kami`=violet. `.badge.el` / `.chip.el` follow the scope's accent. `.dot.*` standalone for dense lists.

### Modals / dialogs
```html
<div class="scrim"><div class="dialog">
  <div class="dialog-head">
    <div><div class="label">Conjure</div><div class="dialog-title">Conjure New Vessel</div></div>
    <button class="dialog-x">×svg</button>
  </div>
  <div class="dialog-body">…</div>
  <div class="dialog-foot"><button class="btn btn-ghost">Cancel</button>
    <button class="btn btn-primary">✦ Begin the Ritual</button></div>
</div></div>
```
- `.scrim` = warm fixed overlay + blur, centers the dialog. `.dialog` is the most-inked object (2px border + keyline). Destructive rites: vermilion `.label` kicker + `.btn-danger`. Config modals may take a `data-element` scope.

> **⚠ INVIOLABLE RULE — No native browser dialogs, ever.**
> `confirm()`, `alert()`, and `prompt()` are unconditionally forbidden in the Kotodama engine UI (the Grimoire). They break the aesthetic contract and render outside design-system control. Every confirmation, warning, and destructive action in the Grimoire MUST use the `.scrim` + `.dialog` pattern. Destructive actions take a vermilion `.label` kicker and `.btn-danger` CTA. Affirmative actions use `.btn-primary` (gilded gold). This rule applies equally to AI-generated code — no exceptions for prototypes or placeholders.

### Toasts / flash messages
```html
<div class="toast success"><span class="t-ic">✔svg</span>
  <div><div class="t-title">Vessel conjured</div><div class="t-msg">…</div></div></div>
<div class="flash ok"><span class="fi">✦</span> Inline flash message.</div>
```
- `toast` variants `info / success / warn / danger` set a 4px colored left edge + icon. `.flash` (in the Grimoire page) is the compact inline strip for Flask flash categories.

### Nav / sidebar
```html
<aside class="sidebar">
  <div class="nav-group"><div class="nav-head">Sanctum</div>
    <a class="nav-item active"><span class="ji">色</span> The Scrying Pool</a>
  </div>
</aside>
```
- `paper-2` band, 1.5px ink right border. Active item: inked outline + accent tab on the left edge + accent kanji. `.ji` is the kanji/rune glyph slot.

### Seal / mark
```html
<div class="seal gilded"><span class="seal-char">神</span></div>
```
- Ringed kanji stamp (`.gilded` = gold edge) for the brand mark and crests. `.watermark` drops a giant faint kanji behind content; `.el-watermark` drops the element sigil.

---

## 6 · Tailwind theme map

Paste into `tailwind.config.js`. Names mirror the CSS tokens.

```js
/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./**/*.{html,js,jinja,py}'],
  darkMode: ['selector','[data-palette="night"]'],
  theme: {
    extend: {
      colors: {
        paper:   { 0:'#F3E8CE', 1:'#FAF3DF', 2:'#ECDDB8', 3:'#E2D0A6', edge:'#D8C390' },
        ink:     { 0:'#1C1813', 1:'#473F31', mid:'#6E6047', lo:'#9A8A68' },
        gold:    { DEFAULT:'#E0AE39', soft:'#EAC56E', deep:'#B5871E' },
        vermilion:{ DEFAULT:'#BF3B2C', soft:'#D9694F' },
        sky:     { DEFAULT:'#4C89AC', soft:'#7FB0CB' },
        teal:    { DEFAULT:'#327A64', soft:'#5FA98C' },
        slate:   { DEFAULT:'#3E5871' },
        warn:    '#C2962B',
        // elements (Day base; ramp stops as deep/soft)
        earth: { deep:'#33602F', DEFAULT:'#4E8A4E', soft:'#7FB079' },
        air:   { deep:'#48637E', DEFAULT:'#6E8CA8', soft:'#A6BBD0' },
        fire:  { deep:'#8C2F1F', DEFAULT:'#C0432E', soft:'#E0805A' },
        water: { deep:'#27566F', DEFAULT:'#3E7C9A', soft:'#6FAAC4' },
        aether:{ deep:'#593A88', DEFAULT:'#7E5BB0', soft:'#A988D4' },
        // live theming token (set by [data-element])
        accent:{ DEFAULT:'var(--accent)', soft:'var(--accent-soft)', deep:'var(--accent-deep)' },
      },
      fontFamily: {
        display: ['"Marcellus"','"Cormorant Garamond"','Georgia','serif'],
        sans:    ['"Mulish"','system-ui','sans-serif'],
        mono:    ['"JetBrains Mono"','ui-monospace','monospace'],
        kanji:   ['"Zen Kaku Gothic New"','sans-serif'],
        sigil:   ['"Noto Sans Symbols 2"','"Segoe UI Symbol"','sans-serif'],
      },
      borderColor:  { ink:'#1C1813' },
      borderRadius: { card:'4px', control:'3px' },
      boxShadow: {
        1:'inset 0 1px 0 rgba(255,255,255,.55), 0 2px 6px -3px rgba(60,45,18,.35)',
        2:'inset 0 1px 0 rgba(255,255,255,.6), 0 14px 30px -18px rgba(60,45,18,.5)',
        modal:'inset 0 1px 0 rgba(255,255,255,.5), 0 40px 80px -30px rgba(40,28,8,.65)',
      },
      letterSpacing: { eyebrow:'.30em', label:'.22em', btn:'.16em' },
    },
  },
};
```

> **Recommended:** keep `kotodama.css` loaded even with Tailwind — it carries the
> `[data-element]` + `[data-palette="night"]` rebind logic, the sigil glyphs, and
> the tarot/deck keyframes that Tailwind utilities can't express. Use Tailwind for
> layout and the `accent.*` token for element-aware accents
> (`text-accent`, `border-accent`, `bg-accent/10`).

Tailwind equivalents of the core recipes:
- **Sigil button:** `font-mono uppercase tracking-btn text-[11px] px-[18px] py-[10px] rounded-control text-accent-deep border border-accent/55 bg-accent/[.08] hover:bg-accent/[.16] hover:border-accent` (prefix the `--sigil` glyph via the `.sigil-btn` class or a `::before`).
- **Gold primary:** `font-mono uppercase tracking-btn text-[11px] px-[18px] py-[10px] rounded-control text-[#1F1A12] border border-gold-deep bg-gradient-to-b from-gold-soft to-gold shadow-1`
- **Elemental card:** `relative bg-paper-1 border-[1.5px] border-accent/55 rounded-card shadow-2` inside a `data-element` scope.
- **Input:** `w-full bg-paper-1 border-[1.5px] border-ink/40 rounded-control px-[13px] py-[11px] focus:border-gold-deep focus:bg-white focus:ring-4 focus:ring-gold/30`
- **Table head:** `bg-paper-2 font-mono uppercase tracking-label text-[10px] text-ink-mid border-b-[1.5px] border-ink`

---

## 7 · Voice & naming

Keep ritual vocabulary for admin actions/objects; plain language client-side.

| Plain | Kotodama term | Seal |
|---|---|---|
| Tenant / instance | **Vessel** | 器 |
| Elemental class | **Affinity** | 属 |
| Create instance | **Conjure** | 召 |
| Enable / disable feature | **Cast / Dispel** | 灯 |
| Suspend | **Banish** | 封 |
| Edit config | **Inscribe Runes** | 書 |
| Snapshot to template | **Capture Echo** | 写 |
| Dashboard | **The Scrying Pool** | 池 |
| Superuser | **KamiSama** | 神 |
| Template library | **The Forge** | 炉 |
| The admin app | **The Grimoire** | 館 |

**Do:** short imperative button copy ("Conjure", "Banish", "Cast"). Eyebrows in mono caps. Sigils + kanji as decorative seals.
**Don't:** require kanji/sigils to understand a control · gild more than one action per view · use pure white surfaces · hard-code an element hex where `var(--accent)` works · round corners past 4px · set `font-weight:600+` on Marcellus.

---

## 8 · Mapping to the app

Wire the system into the Flask/Jinja templates:

| Template / surface | Use |
|---|---|
| `base.html` shell | `data-element="aether"` on `<body>`; sidebar `.sidebar`, topbar, `data-palette` on `<html>` |
| Login / gate | `.login-screen` pattern (aether wash) + `.inked.framed` form + `.btn-primary` |
| Dashboard | `.banner`, `.stat` cards (one per element), `.table-wrap` registry |
| Vessel list row | `<tr>` + `.badge.el` affinity, `.sigil-btn.btn-sm` row actions |
| Vessel detail | scope the page `data-element="<affinity>"`; `.tcard.elemental` header, `.cast` / `.switch` feature toggles |
| Conjure modal | `.scrim` + `.dialog`, gold `.btn-primary` “✦ Begin the Ritual” |
| Inscribe Runes | `.inked.el-ground` panel scoped to the vessel's element + `.switch` rows |
| Flash messages | `.flash.ok/.warn/.err` (map Flask categories: success→ok, warning→warn, error/danger→err) |
| First paint of a registry | optional: deal rows in with the tarot `.dealt` draw |

**To theme a vessel:** set `data-element` to its affinity once on the page wrapper; every accent, sigil, glow and elemental card inside follows. Switching a vessel's element is a one-attribute change — that's the seamless-redesign guarantee.

---

## 9 · Files
- `kotodama.css` — full stylesheet: tokens, elemental layer, every component class. Production-ready.
- `Kotodama Design Language.html` — visual reference; renders all tokens + components, with live Day/Night + element switchers and the tarot draw.
- `Kotodama Grimoire.html` — the admin screens (dashboard, registry, modals, inscribe-runes, flash, login) assembled in the system.
- `CLAUDE.md` — this document.
