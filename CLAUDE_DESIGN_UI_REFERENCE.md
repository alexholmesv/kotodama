# Kotodama Admin UI — Design Reference for Claude Design

> Feed this document to Claude Design to fully understand the Kotodama engine's admin interface (the "KamiSama Grimoire") so it can redesign, refine, or retheme any part of the UI seamlessly.

---

## 1. What This Is

The **KamiSama Grimoire** is the hidden root-admin panel for the Kotodama multi-tenant SaaS engine. It is accessed at `/{ADMIN_SECRET_PATH}/the_scrying_pool` (default: `/kami_k9x7_sanctum/the_scrying_pool`). Only the KamiSama superuser can reach it — tenants never know it exists.

**Tech stack:** Flask 3.x + Jinja2 templates + Tailwind CDN (no build step). All styles are inline in the templates via `<style>` blocks and Tailwind utility classes.

---

## 2. Current Design Language

### 2.1 Aesthetic

**Dark occult / mystical terminal.** Black-purple gradient backgrounds, violet borders and glows, amber/gold action elements, monospaced typography throughout, sparse decorative rune symbols. Feels like a secret command console for a magical bureaucracy.

### 2.2 Color Palette

All colors come from a Tailwind `config` block (`sanctum` + `grimoire` custom palettes) plus vanilla Tailwind grays:

| Token | Hex | Usage |
|-------|-----|-------|
| `sanctum-400` | `#a366ff` | Active nav links, accent text |
| `sanctum-500` | `#8833ff` | — |
| `sanctum-600` | `#7011ee` | Nav active bg gradient, primary buttons |
| `sanctum-700` | `#5c0dc4` | Deep purple, sidebar borders |
| `sanctum-800` | `#4a0ea0` | Card borders, rune button border |
| `sanctum-900` | `#360b78` | Row dividers, table borders, sidebar border |
| `sanctum-950` | `#1e054a` | Background gradient start |
| `grimoire-300` | `#e0b055` | Gold heading text on vessel table stats |
| `grimoire-400` | `#c8882a` | "Veil" button color |
| `grimoire-500` | `#a86010` | Gold eyebrow labels |
| Page BG | `radial-gradient(ellipse at top, #1e054a 0%, #0a0014 60%, #000000 100%)` | Full-page background |
| Sidebar BG | `linear-gradient(180deg, #100025 0%, #06000f 100%)` | Left sidebar |
| Row dividers | `#1a0030` | Table row borders |
| `gray-200` | `#e5e7eb` | Light text |
| `gray-300` | `#d1d5db` | Header text |
| `gray-400` | `#9ca3af` | Label text on tables |
| `gray-500` | `#6b7280` | Muted labels |
| `gray-600` | `#4b5563` | Eyebrow/caption text |
| `gray-700` | `#374151` | Very muted |
| `gray-800` | `#1f2937` | Inline dark surfaces |
| `gray-900` | `#111827` | Card backgrounds in forms/details |
| `gray-950` | `#030712` | Login page background |
| Green pill | `#4ade80` / border `#166534` | "● attuned" status |
| Red pill | `#f87171` / border `#7f1d1d` | "● suspended" status |
| Yellow/amber warning | `#fbbf24` / bg `#451a03` | One-time password reveal |

### 2.3 Typography

**Courier New** monospace is used throughout — there are no Google Fonts in the admin. All text is set in `font-mono` (Tailwind class mapping to `'Courier New', Courier, monospace`). Text is almost always `text-xs` (12px) with `tracking-wider` or `tracking-widest` and `uppercase`.

### 2.4 Borders & Shadows

| Element | Style |
|---------|-------|
| Sidebar border | `1px solid #360b78` |
| Table borders | `1px solid #360b78` |
| Card borders (glass) | `1px solid #360b78` or `1px solid gray-800` |
| Row dividers | `1px solid #1a0030` |
| Login card shadow | `box-shadow: 0 25px 50px -12px rgba(30,5,74,1)` (Tailwind `shadow-2xl shadow-sanctum-950`) |
| Conjure modal shadow | `0 0 40px rgba(200,136,42,0.2), 0 0 80px rgba(112,17,238,0.08)` |

### 2.5 Special Effects

- **`.rune-flicker`**: CSS animation `runeFlicker` — opacity 1→0.6→0.8→1 on a 4s ease-in-out loop. Applied to the ᛭ sigil in the sidebar and footer.
- **Hover glows** on action buttons: `conjure-btn`, `veil-btn`, `rune-btn` each glow a different color on hover (amber, gold, purple respectively).
- **Backdrop blur** on main header: `backdrop-filter: blur(8px)`.

---

## 3. Page Layout

### 3.1 Shell Layout (all pages except login)

**File:** `kotodama_admin/templates/base_admin.html`

```
┌──────────────────────────────────────────────────────────────┐
│  Sidebar (240px fixed, full height)                          │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ Header section                                          │ │
│  │   ᛭ sigil + 言霊 / KOTODAMA + "✦ KamiSama Grimoire ✦" │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ Nav links (space-y-1)                                   │ │
│  │   ◈ The Scrying Pool                                    │ │
│  │   ⬡ Vessel Registry                                     │ │
│  │   ⚿ Template Forge                                      │ │
│  │   ⊛ Audit Runes                                         │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ Footer section                                          │ │
│  │   "Attuned Sigil" + "KamiSama ✦ Active"                │ │
│  │   ⏻ Banish Session (logout)                            │ │
│  └─────────────────────────────────────────────────────────┘ │
│                                                              │
│  Main column (flex-1)                                        │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ Header bar                                              │ │
│  │   [◈ section icon] [SECTION TITLE]    [engine v] [badge]│ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ Flash messages (if any)                                 │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ {% block content %}                                     │ │
│  │   (page-specific content)                               │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ Footer: "言霊 Kotodama · Sacred Vernacular Engine" · ᛭  │ │
│  └─────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────┘
```

The full layout is `flex` (row). Sidebar is `w-60 flex flex-col min-h-screen shrink-0`. Main is `flex-1 flex flex-col min-h-screen`.

---

## 4. Component Inventory

### 4.1 Sidebar Nav Link

```html
<a href="..." class="flex items-center gap-3 px-3 py-2.5 rounded text-xs tracking-wider uppercase transition-all">
  <span class="text-base">◈</span>
  <span>The Scrying Pool</span>
</a>
```

**States:**
- **Inactive**: `color: gray-500`, `hover:text-sanctum-300 hover:bg-sanctum-950/40`, `border-left: 2px solid transparent`
- **Active**: `color: sanctum-300`, bold, `background: linear-gradient(90deg, rgba(112,17,238,0.25), rgba(112,17,238,0.05))`, `border-left: 2px solid #7011ee`

### 4.2 Vessel Registry Table

Dark glass table, `rgba(10,0,20,0.6)` background with `1px solid #360b78` border.

**Columns:** Vessel · Affinity · Subdomain · Status · Summoned · Actions

**Row hover:** `rgba(112,17,238,0.07)` background tint.

**Status cells:**
- Active → `<span class="text-green-400 text-xs border border-green-900 bg-green-950/50 px-2 py-0.5 rounded">● attuned</span>`
- Suspended → same structure but `text-red-400 border-red-900 bg-red-950/50`

**Action buttons in rows:**
- "◈ Veil" — amber/gold: `border: 1px solid #5c3808`, `background: rgba(160,96,16,0.1)`, `color: #c8882a`, hover glow
- "⚿ Runes" — purple: `border: 1px solid #4a0ea0`, `background: rgba(112,17,238,0.1)`, `color: #a366ff`, hover glow

### 4.3 Stat Cards (Scrying Pool dashboard only)

3-column grid. Each card: `rounded-lg p-5`, `background: rgba(16,0,37,0.8)`, `border: 1px solid #360b78`.

```
┌──────────────────────┐
│ ⬡ ACTIVE VESSELS     │  ← eyebrow: gray-600, uppercase, tracking-widest
│                      │
│  7                   │  ← 3xl bold, color varies per card
└──────────────────────┘
```

- Card 1 (Active Vessels): number in `sanctum-400` purple
- Card 2 (Total Vessels): number in `#e0b055` gold (`grimoire-300`)
- Card 3 (Suspended): number in `red-600`

Background decorative icon: large symbol, 5% opacity, bottom-right.

### 4.4 Grimoire Header Banner (Scrying Pool only)

A banner above the vessel registry:
- `background: linear-gradient(135deg, rgba(112,17,238,0.15), rgba(30,5,74,0.4))`
- `border: 1px solid #360b78`
- Top-right: large faded ᛭ (10% opacity, decorative)
- Eyebrow: `text-sanctum-500 uppercase tracking-[0.4em]`
- Heading: `text-lg font-bold text-white tracking-widest`

### 4.5 "Conjure New Vessel" Modal

Triggered by "✦ Conjure New Vessel" button.

- Dark modal backdrop: `rgba(0,0,0,0.75)` + `backdrop-filter: blur(4px)`
- Modal card: `max-width: 512px`, `background: linear-gradient(135deg, #0e0022, #06000f)`, `border: 1px solid #6b4c08`, amber box-shadow glow
- Header: amber eyebrow label + white bold title + ✕ close
- Body: form with dark inputs (`rgba(20,0,40,0.6)` bg, purple border, purple focus)
- Submit: "✦ Begin the Ritual" — amber button (`border: #8a6a10`, `background: rgba(200,136,42,0.15)`, `color: #e0b055`)

**Form fields:**
- Vessel Slug (text) + Display Name (text) — 2-col grid
- Subdomain (text) + Elemental Affinity (select) — 2-col grid
- Custom Domain (text) — full width
- "Initialize git repository" — checkbox with purple `accent-color`

### 4.6 "Inscribe Runes" Modal (inline in Scrying Pool)

Per-vessel. Purple-border variant:
- `border: 1px solid #4a0ea0`, `box-shadow: 0 0 40px rgba(112,17,238,0.2)`
- Header section: purple eyebrow + vessel name + slug
- Toggle rows: Tailwind toggle switches — gray off → `sanctum-700` purple on (multi-role views), gray off → `green-700` on (feature flags)
- Core features: `opacity-40 pointer-events-none` (cannot be toggled)
- Submit: "⚿ Save Runes" purple button

### 4.7 Flash Messages

Bordered strips inside the main column, above content:

```html
<div class="mb-2 px-4 py-2.5 rounded text-xs tracking-wide flex items-center gap-2 border ...">
  <span>✦ / ⚠ / ✕</span> message text
</div>
```

- Success: `bg: rgba(0,30,10,0.6)`, `border: #14532d`, `text-green-400`
- Warning: `bg: rgba(30,20,0,0.6)`, `border: #713f12`, `text-yellow-400`
- Error: `bg: rgba(30,0,0,0.6)`, `border: #7f1d1d`, `text-red-400`

### 4.8 Breadcrumb

Simple inline row above page content:
```
← Registry  /  vessel-slug
```
`text-xs text-gray-600 hover:text-sanctum-400 uppercase tracking-wider`

### 4.9 Glass Panel Card (used in vessel_detail, inscribe_runes, summon_owner)

Two variants:

**Purple glass** (Scrying Pool / vessel detail):
```css
background: rgba(10,0,20,0.6);
border: 1px solid #360b78;
border-radius: 0.5rem; (rounded-lg)
```

**Gray-900 opaque** (forms, info panels):
```css
background: #111827; (gray-900)
border: 1px solid #1f2937; (gray-800)
border-radius: 0.5rem;
```

### 4.10 Vessel Detail — Status Bar

Full-width row showing vessel name + slug + affinity + status pill + action buttons. Same purple-glass background.

### 4.11 Vessel Detail — Definition List

Key-value pairs inside a card:
- `<dt>`: `text-gray-700 w-32 shrink-0` — label
- `<dd>`: `text-gray-400 font-mono break-all` — value

### 4.12 Feature Toggle Rows

Inside "Active Runes" card and Inscribe Runes page:
```
Wealth Tapestry                          ●  (green dot = enabled)
Client CRUD          Core · always active ○  (gray dot = off)
```

Multi-role toggle uses full Tailwind `peer` pattern (`w-11 h-6`, white thumb, gray-700 → sanctum-600 track).
Feature flags: same but gray-700 → green-700 track.

### 4.13 Owner Table (Vessel Detail)

Standard glass table. Columns: Name · Email · Status · Provisioned.
- Active owner: `text-green-500 ● active`
- Inactive: `text-red-500 ● inactive`

### 4.14 Suspension Controls (Vessel Detail)

- Active vessel → text input for reason + "Suspend Vessel" button (red border, `hover:bg-red-950/50`)
- Suspended vessel → reason displayed + "Reactivate Vessel" button (green border, `hover:bg-green-950/50`)

### 4.15 Audit Log Table (audit_log.html)

`bg-gray-900 border border-gray-800` container (slightly different from purple-glass used elsewhere).
Columns: Actor · Action · Vessel · Details · IP · Timestamp.
- Actor: `text-sanctum-400` (purple)
- Action: `text-gray-300 font-mono`
- Row hover: `hover:bg-gray-800/40`

### 4.16 Template Forge Cards (templates_dashboard.html)

3-column grid. Each card: `bg-gray-900 border border-gray-800 rounded-lg p-5 hover:border-sanctum-800`.
Shows archetype name + path + disabled action buttons.

### 4.17 Inscribe Runes — API Keys Section

Password inputs with `bg-gray-800 border border-gray-700 text-sm rounded px-3 py-2`. Focus → `border-sanctum-600`.
- Existing key: `✓ set` in `text-green-500`
- Clear checkbox: `accent-red-500`
- Dynamic "Add Custom Key" rows via JS DOM insertion.

### 4.18 Summon Owner — Two-Column Layout

Left: form card with inputs + submit button.
Right: numbered list of what the action does, with vessel context at bottom.

**One-time password reveal:** `bg-yellow-950 border border-yellow-800`, password in `text-yellow-300 font-mono tracking-wider` inside a dark inner box. Copy button inline.

---

## 5. Login Page (`admin_login.html`)

Standalone page (no sidebar).

```
┌─────────────────────────────────────────────┐
│  bg-gray-950 (very dark)                    │
│                                             │
│  Center column (max-w-sm):                  │
│                                             │
│    言霊 (sanctum-400, tracking-[0.4em])     │
│    KOTODAMA (white, 2xl bold, tracking-widest│
│    Sanctum Gateway (gray-500)               │
│                                             │
│  ┌─────────────────────────────────────┐   │
│  │ bg-gray-900 border border-sanctum-900│   │
│  │ rounded-lg p-8 shadow-2xl           │   │
│  │                                     │   │
│  │  [error strip if any]               │   │
│  │                                     │   │
│  │  Ritual Email (label)               │   │
│  │  [email input]                      │   │
│  │                                     │   │
│  │  Invocation Key (label)             │   │
│  │  [password input]                   │   │
│  │                                     │   │
│  │  [Enter Sanctum — full-width btn]   │   │
│  └─────────────────────────────────────┘   │
│                                             │
│  "Unauthorized access is forbidden..."     │
└─────────────────────────────────────────────┘
```

- Labels: `text-gray-400 text-xs tracking-wider uppercase`
- Inputs: `bg-gray-800 border border-gray-700 text-white text-sm rounded px-3 py-2 focus:border-sanctum-600 focus:ring-1 focus:ring-sanctum-600`
- Button: `bg-sanctum-700 hover:bg-sanctum-600 text-white font-semibold py-2 px-4 rounded tracking-widest text-sm uppercase`

---

## 6. Pages & Routes

| Page | URL (relative to secret path) | File | Description |
|------|-------------------------------|------|-------------|
| Login | `/login` | `admin_login.html` | Standalone auth page |
| Scrying Pool | `/the_scrying_pool` | `base_admin.html` (default block) | Dashboard: stats + vessel registry + audit |
| Vessel Registry | `/vessels` | (extends `base_admin.html`) | Full registry list |
| Vessel Detail | `/vessels/{slug}` | `vessel_detail.html` | Single vessel: info, runes, owners, audit, controls |
| Template Forge | `/templates` | `templates_dashboard.html` | Archetype card grid |
| Audit Runes | `/audit` | `audit_log.html` | Full platform audit log |
| Inscribe Runes | `/vessels/{slug}/runes` | `inscribe_runes.html` | Feature flags, API keys, config |
| Summon Owner | `/vessels/{slug}/summon-owner` | `summon_owner.html` | Provision owner account |

---

## 7. Vocabulary (Sacred Vernacular)

The admin UI uses a specific vocabulary that must be preserved in any redesign:

| Admin term | Meaning |
|------------|---------|
| Vessel | Tenant / client instance |
| Vessel Slug | Tenant identifier (e.g. `bigyes`) |
| Elemental Affinity | Tenant business type (dojo, school, gym, etc.) |
| Arcana Tier | Schema prefix |
| KamiSama | Root superuser |
| Runes | Configuration / feature flags |
| Inscribe Runes | Edit vessel configuration |
| Conjure | Create (a new vessel) |
| Summon | Provision (an owner account) |
| Banish Session | Log out |
| Scrying Pool | The dashboard |
| Attuned | Active/live |
| Veil | The tenant-facing app (opening it = "peering through the veil") |
| Grimoire | The admin panel itself |
| Audit Runes | Platform audit log |
| Template Forge | Archetype template directory |

---

## 8. Interactive Behaviors

### 8.1 Modal System

JS functions `openModal(id)` / `closeModal(id)` toggle `hidden` class and `document.body.style.overflow`. Backdrop click also closes. Used for Conjure and Inscribe modals.

### 8.2 Conjure Modal — Subdomain Sync

`syncSubdomain(slug)` auto-fills the subdomain field with `{slug}.localhost` unless user has manually edited it.

### 8.3 Inscribe Runes — Dynamic Key Rows

`addCustomKeyRow()` JS function appends a new key-name + key-value input pair row.

---

## 9. Design Constraints to Preserve

1. **Monospace font throughout** — the `font-mono` class (Courier New) is core to the terminal aesthetic.
2. **Rune symbols** (`◈`, `⬡`, `⚿`, `⊛`, `᛭`, `✦`) serve as icons — they must stay as Unicode characters, not replaced with SVG.
3. **`.rune-flicker`** animation on the ᛭ sigil is intentional brand movement.
4. The **amber/gold vs. purple** distinction is semantic: amber = conjure/create actions; purple = config/rune actions. Preserve this duality.
5. The **purple glass panel** (`rgba(10,0,20,0.6)` + `#360b78` border) is the canonical data display surface. The **gray-900 opaque card** is used for forms/input areas.
6. The `{% block content %}` / `{% block header %}` / `{% block title %}` Jinja structure in `base_admin.html` must be preserved — all pages extend it.

---

## 10. File Map for Changes

```
kotodama_admin/
└── templates/
    ├── base_admin.html        ← LAYOUT: sidebar + main shell + flash messages + footer
    │                            Edit this to retheme: colors, fonts, sidebar, header bar
    ├── admin_login.html       ← Standalone login page (no base_admin)
    ├── vessel_detail.html     ← Vessel detail view (extends base_admin)
    ├── templates_dashboard.html ← Template Forge cards (extends base_admin)
    ├── audit_log.html         ← Audit log table (extends base_admin)
    ├── inscribe_runes.html    ← Feature flag + API key editor (extends base_admin)
    └── summon_owner.html      ← Owner provisioning form (extends base_admin)
```

**To retheme everything:** Edit the Tailwind `config` block in `base_admin.html`. The `sanctum` and `grimoire` color palettes control the entire color scheme. Then update the raw hex values used in `style=""` attributes throughout the same file.

**To change a specific page's layout:** Edit that page's `{% block content %}` — it's self-contained Jinja inside the layout shell.
