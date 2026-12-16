# Style Presets

These are the 12 presets of the design-director style gallery, with the same numbers and names: a number or name from the user ("05", "Bento Showcase") means that preset. Each preset keeps its original values and *signature moves*, because they are what make the style recognisable. The **App / Console** line under each preset says where it fits inside a product or admin console and how to adapt it without breaking shell consistency.

## Adapting a preset to an app / console

Every preset can be used inside an existing app or admin console. Keep its palette, radius, surfaces and signature moves; adjust only these:

- **Scope:** the style lives in the module's content area: the tab panel, the page body and the module's own dialogs. The sidebar, top bar and shared page shell stay as they are.
- **Color:** the preset's palette becomes the module's `--<prefix>-*` tokens. Primary actions, focus rings and selected states keep the project's `--primary`, so the module still reads as the same product; when a preset's accent is blue (01, 05, 08), `--primary` takes its place.
- **Type:** Chinese text stays on `--font-sans` and the baseline scale. The preset's Latin fonts set English and numerals directly (SKILL.md, Typography); tracking, case and italics apply to Latin only. A CJK font a preset suggests (Noto Serif SC, LXGW WenKai…) is a font change: propose it in the brief and wait for the user to confirm.
- **Scale:** marketing-size moves shrink to component scale: a display headline becomes a section title or a key figure, a hero becomes the module's summary block, a marquee becomes a status strip. Tables stay at 13–14px text.
- **Dark presets** (01, 06, 10, 11, and 07 dark): the content area may go dark as one surface, or use the preset's light palette where it gives one. Keep each view on one surface tone.

## Feature → style

| Feature / module | First choice | Alternative |
|---|---|---|
| Ledgers, filtered queries, bulk actions (to-dos, materials, templates, customers, settings, connectors) | 08 Data-Dense Pro | 07 Industrial Blueprint |
| Create / edit dialogs, ordering and other dense data-entry forms | 08 Data-Dense Pro | — |
| Schedules & Gantt, process routes, BOM, drawings & CAD preview, spec sheets | 07 Industrial Blueprint | 08 Data-Dense Pro |
| Login and brand entry pages | 07 Industrial Blueprint | 01 Precision Dark |
| AI chat, side-panel assistant, engineering/agent results | 01 Precision Dark | 09 Warm Minimal |
| Knowledge base, document preview, long Markdown | 09 Warm Minimal | 01 Precision Dark |
| Assessment reports, analysis conclusions, printable or exported views | 02 Swiss Editorial | 09 Warm Minimal |
| Home, cockpit, module overviews (dashboard, cockpit) | 05 Bento Showcase | 08 Data-Dense Pro |
| Contracts, orders & settlement modules (summary cards may use 05 Bento Showcase) | 08 Data-Dense Pro | 05 Bento Showcase |
| Other standard console tabs | Continue the project baseline (flat, solid), borrowing details from 08 / 07 | — |

For a feature not in the table, use the general scenario map below when the feature matches one of its scenarios; otherwise decide by its main content shape: table → 08, drawing or timeline → 07, conversation → 01, long text → 09, headline numbers → 02, multi-module summary → 05.

### General scenario map

| Scenario | First choice | Alternative |
|---|---|---|
| ERP / supply-chain / ops admin console | 08 Data-Dense Pro | 07 Industrial Blueprint |
| Manufacturing / logistics marketing site | 07 Industrial Blueprint | 02 Swiss Editorial |
| Developer portal / Open API docs | 06 Terminal Mono | 01 Precision Dark |
| SaaS tool / AI assistant product | 01 Precision Dark | 10 Aurora Glass (restrained) |
| Feature launch / product page | 05 Bento Showcase | 01 Precision Dark |
| Corporate site, annual report, case studies | 02 Swiss Editorial | 03 Editorial Serif |
| Brand storytelling, blog, emotional consumer app | 03 Editorial Serif | 12 Ink & Paper 东方留白 |
| Internal tools, knowledge base, docs | 09 Warm Minimal | 08 Data-Dense Pro |
| Campaign, event, Gen-Z consumer | 11 Acid Retro-Future | 04 Neo-Brutalism |
| Indie product, playful startup | 04 Neo-Brutalism | 05 Bento Showcase |
| Chinese cultural / premium brand | 12 Ink & Paper 东方留白 | 03 Editorial Serif |

---

## 01 · Precision Dark (Linear / Vercel lineage)
**Vibe:** engineered, quiet, fast. Light comes from the content, not decoration.
- **Type:** Geist 500–600 display (tracking −0.035em), Geist 400 body, Geist Mono for shortcuts and IDs. CJK: HarmonyOS Sans SC / PingFang SC.
- **Palette:** bg `#08090A` · surface `#101113` / `#17181B` · border `rgba(255,255,255,.08)` · text `#F2F3F4` · muted `#8A8F98` · accent `#4C8DFF` (alt: lime `#C6F432`)
- **Radius:** 6 / 10 / 14 · **Shadow:** almost none; elevation through surface lightness + a 1px inner top highlight `inset 0 1px 0 rgba(255,255,255,.06)`
- **Layout:** left-aligned hero, product screenshot bleeding off the right edge, dense feature rows instead of cards.
- **Signature moves:** a faint radial spotlight behind the hero (accent at 8–12% opacity); a 1px gradient border on the one hero card (mask trick); `⌘K` keyboard chips; a fine 64px grid fading out at the edges.
- **Avoid:** more than one glow; purple accents (it becomes generic AI-SaaS).
- **App / Console:** AI chat and side-panel assistants. For light-mode consoles, use a light translation: fixed header, input pinned at bottom, independently scrolling message area; elevation through surface lightness `#fff` → `#f8f9fc` → `#f3f4f8` plus the inner top highlight; tool calls and sources as small pills; shimmer only while something runs; at most one subtle primary radial glow (≤8%) behind the empty-state home.

## 02 · Swiss Editorial (International Typographic Style)
**Vibe:** confident, rational, typographic. Grid and scale do all the work.
- **Type:** Archivo 800 (width 100–110) display at huge sizes, tracking −0.04em; Archivo 400 or IBM Plex Sans body. CJK: Noto Sans SC 700 headings.
- **Palette:** bg `#FFFFFF` (or `#F2F0EB`) · text `#0A0A0A` · muted `#6B6B6B` · rule `#0A0A0A` · accent signal red `#E4002B`
- **Radius:** 0 everywhere · **Shadow:** none
- **Layout:** strict 12-col grid, flush-left/ragged-right, numbered sections `01 —`, big numerals, asymmetric whitespace, rules spanning full width.
- **Signature moves:** a display word that crops off the viewport edge; a red square or bar as the only color; caption text in small caps next to giant type.
- **Avoid:** rounded corners, gradients, icons in boxes.
- **App / Console:** assessment reports, analysis conclusions, printable and exported views. Key figures at 32–48px with `tabular-nums` beside 12px captions; the conclusion sentence bolded at the start of each section; the layout survives `@media print`. Signal red marks emphasis only, apart from error states. On data views, group content in blocks and whitespace and keep full-width rules for section breaks—avoid building dense lists from divider rules alone (they hurt scannability).

## 03 · Editorial Serif (Magazine)
**Vibe:** literate, warm, premium. Reads like a well-designed print feature.
- **Type:** Fraunces (opsz high, 400–600; *italic* for emphasis words) or Newsreader display; Instrument Sans body. CJK: Noto Serif SC / Source Han Serif headings, Noto Sans SC body.
- **Palette:** bg `#F6F1E7` · surface `#FBF8F2` · text `#1C1917` · muted `#78716C` · rule `#D6CFC2` · accent burnt orange `#C2410C`
- **Radius:** 2 / 4 · **Shadow:** none; hairline rules instead
- **Layout:** column grid with marginalia, pull quotes, image + caption pairs, generous leading.
- **Signature moves:** an italic serif word inside an upright headline ("Ship *quietly*."); drop caps; tiny uppercase kicker above each headline; thin double rules.
- **Avoid:** sans-only headings, saturated UI colors.
- **App / Console:** release notes, knowledge articles, case write-ups, notices sent to customers. Before a serif face is confirmed, carry it through the warm paper palette, kickers, double rules, pull quotes and the burnt-orange accent; italics stay on Latin words.

## 04 · Neo-Brutalism
**Vibe:** loud, honest, fun. Looks hand-built on purpose.
- **Type:** Bricolage Grotesque 800 or Archivo Black display; Space Grotesk / IBM Plex Mono body. CJK: Noto Sans SC 900.
- **Palette:** bg `#FFFDF5` · ink `#111111` · yellow `#FFD23F` · coral `#FF6B6B` · mint `#3DDC97` · blue `#4D7CFE`
- **Radius:** 0–8 · **Border:** 2–3px solid `#111` · **Shadow:** hard offset `4px 4px 0 #111`
- **Layout:** chunky blocks, deliberate misalignment, stickers rotated −3° to 4°.
- **Signature moves:** on hover, buttons translate(−2px,−2px) as the shadow grows to 6px, and pressing collapses it to 0; marquee ticker; highlighter swashes behind words.
- **Avoid:** soft shadows, gradients, more than 3 flat colors in one viewport.
- **App / Console:** onboarding, empty states, playful internal tools. Dense views drop to 2px borders and `3px 3px 0` shadows, keeping 3px / `4px 4px 0` for blocks and buttons; a table inside keeps plain rows within one brutal frame.

## 05 · Bento Showcase
**Vibe:** Apple-keynote feature grid. Every tile is a tiny live product moment.
- **Type:** Geist 600 headings, Geist body; Instrument Serif *italic* for one accent word per section.
- **Palette:** bg `#F5F5F4` · tile `#FFFFFF` · border `#E7E5E4` · text `#1C1917` · muted `#78716C` · each tile may carry one soft tint (`#EEF4FF`, `#F0FDF4`, `#FFF7ED`)
- **Radius:** 20–24 tiles, 12 inner · **Shadow:** `0 1px 2px rgba(0,0,0,.04)` only
- **Layout:** CSS grid with mixed spans (2×2, 1×2, 2×1); one hero tile; gaps 12–16px.
- **Signature moves:** tiles contain *real UI fragments* (a mini chart, a chat bubble, a toggle that works), never icon + paragraph; subtle tilt or parallax on hover.
- **Avoid:** equal-size tiles; stock 3D illustrations.
- **App / Console:** home, cockpit, module overviews and summary areas. The hero tile carries the module's main figure, the other tiles carry real data fragments (a progress bar, a mini chart, the next due item); on data views the border darkens on hover in place of tilt. The italic accent word applies to Latin words; in Chinese, color carries the accent.

## 06 · Terminal Mono
**Vibe:** built by engineers for engineers. Text-first, precise, a little retro.
- **Type:** JetBrains Mono for everything, or IBM Plex Mono headings + IBM Plex Sans body. CJK: Sarasa Mono SC / Noto Sans Mono CJK SC.
- **Palette:** bg `#0C0C0C` · surface `#141414` · border `#262626` · text `#D4D4D4` · muted `#737373` · accent green `#3DDC84` (alt amber `#FFB000`)
- **Radius:** 0–4 · **Shadow:** none
- **Layout:** code block as the hero; docs with a left nav and a right "on this page" rail; request/response side-by-side.
- **Signature moves:** `$` prompt lines, blinking caret, ASCII/box-drawing dividers `──`, status line footer, copy buttons on every snippet; a faint scanline only on the hero.
- **Avoid:** illustrations, rounded pill buttons.
- **App / Console:** connector setup, API keys and webhooks, sync and run logs, agent traces. Use it as a dark log or request/response panel inside the page, or for the whole content area.

## 07 · Industrial Blueprint
**Vibe:** engineering drawing. Precise, technical, trustworthy for manufacturing and supply chain.
- **Type:** IBM Plex Sans Condensed 600 uppercase display (tracking +0.02em); IBM Plex Sans body; IBM Plex Mono for part numbers and data. CJK: Noto Sans SC.
- **Palette (dark):** bg `#0E2238` · grid lines `rgba(150,200,255,.14)` · text `#E3EEF9` · muted `#8DA6C0` · accent safety orange `#FF6A13`
  **(light):** bg `#EEF1F3` concrete · ink `#111827` · grid `rgba(17,24,39,.08)` · accent `#FF6A13`
- **Radius:** 0–2 · **Shadow:** none
- **Layout:** 24px grid background, cards with corner crop marks, spec tables, numbered callouts.
- **Signature moves:** dimension-line annotations (`├── 1200 mm ──┤`); part labels like `SKU-0042 / REV.B`; a diagonal hazard stripe used once; mono metadata in corners.
- **Avoid:** soft gradients, playful illustration.
- **App / Console:** schedules & Gantt, process routes, BOM, drawings and CAD preview, spec sheets, and technical/brand login pages. Data pages use the light palette with the grid only on canvas or drawing areas; part numbers, revisions and dimensions in `ui-monospace` with `tabular-nums`; drawing left, parameters right.

## 08 · Data-Dense Pro (ops console / Bloomberg-lite)
**Vibe:** a tool for experts who sit in it 8 hours a day. Calm, dense, scannable.
- **Type:** IBM Plex Sans (or Geist) 13–14px UI, 600 for headings; IBM Plex Mono / tabular-nums for figures. CJK: HarmonyOS Sans SC / PingFang SC 13–14px.
- **Palette (light):** bg `#F7F8FA` · surface `#FFFFFF` · border `#E4E7EC` · text `#101828` · muted `#667085` · accent `#1F6FEB` · success `#12B76A` · warn `#F79009` · danger `#F04438`
  **(dark):** bg `#0B0D10` · surface `#12151A` · border `#232831` · text `#E6E8EB` · muted `#8B94A3`
- **Radius:** 4 / 6 / 8 · **Shadow:** `0 1px 2px rgba(16,24,40,.05)` on popovers only
- **Layout:** collapsible sidebar, sticky page header with filters, split panes (list ↔ detail drawer), 32–36px table rows.
- **Signature moves:** inline sparklines in table cells; `⌘K` command palette; status dots; saved-view tabs; keyboard hints in tooltips; numbers that animate on change.
- **Avoid:** big hero banners in an app, oversized KPI icons, card-per-metric sprawl.
- **App / Console:** ledgers, filtered lists, bulk actions and dense create / edit forms. The console's sidebar belongs to the shell; inside the page use a sticky filter bar, a bulk-action bar that appears when rows are selected, and 36–40px rows to match existing console tables.

## 09 · Warm Minimal (Notion / Arc lineage)
**Vibe:** soft, friendly, focused. Paper-like calm for tools people live in.
- **Type:** Instrument Sans body, Instrument Serif for page titles; Geist Mono for code. CJK: LXGW WenKai for titles (warmth), PingFang SC body.
- **Palette:** bg `#FBFAF8` · surface `#FFFFFF` · border `#ECE9E4` · text `#2B2A28` · muted `#8C8984` · accent forest `#2F6F4F` (alt clay `#B5543C`)
- **Radius:** 8 / 12 · **Shadow:** `0 1px 0 rgba(0,0,0,.04), 0 6px 20px -10px rgba(0,0,0,.12)`
- **Layout:** centered 720px reading column inside a quiet sidebar shell; lots of air.
- **Signature moves:** highlighter-marker text emphasis; emoji-free page icons as monochrome glyphs; slash-command style menus; gentle 200ms fades.
- **Avoid:** saturated colors, heavy borders.
- **App / Console:** knowledge base, document preview, long Markdown. A 680–720px reading column, body 15px with line-height 1.75; table of contents and metadata at the side, de-emphasized; highlighter emphasis on search hits.

## 10 · Aurora Glass (with restraint)
**Vibe:** atmospheric and premium for AI or consumer products. The glow carries the mood, the UI stays crisp.
- **Type:** Bricolage Grotesque 700 display (or Geist 600), Geist body.
- **Palette:** bg `#07080C` · aurora blobs teal `#2DD4BF`, amber `#F59E0B`, rose `#F43F5E` at 25–35% opacity, `blur(120px)` · glass `rgba(255,255,255,.05)` · border `rgba(255,255,255,.10)` · text `#F4F4F5` · muted `#A1A1AA`
- **Radius:** 16 / 24 · **Glass:** `backdrop-filter: blur(16px) saturate(140%)` + inner top highlight
- **Layout:** one hero device or chat mock floating over the aurora; everything else sits on solid surfaces.
- **Signature moves:** glass on 1–2 surfaces only; an SVG noise overlay at 4–6% to kill banding; the aurora drifts very slowly (60s+, disabled under reduced motion).
- **Avoid:** purple→blue palettes (the cliché), glass on every card, text over busy blobs.
- **App / Console:** in light-mode consoles, use a light translation: white frosted glass over a pale fog canvas, with fallbacks for no blur support, reduced transparency and forced colors; restrict it to focused modal dialogs or spotlight panels.

## 11 · Acid Retro-Future
**Vibe:** club flyer meets Y2K. High energy for campaigns and events.
- **Type:** Unbounded 800 display (often outlined with `-webkit-text-stroke`), Space Grotesk / Geist Mono body.
- **Palette:** bg `#0A0A0A` · acid `#C6FF00` · hot pink `#FF3EA5` · chrome gradient `linear-gradient(180deg,#FFFFFF,#9CA3AF 50%,#F3F4F6)` · text `#F5F5F5`
- **Radius:** pill buttons, 0 elsewhere
- **Layout:** full-bleed giant type, marquee bands, sticker badges, a tilted grid.
- **Signature moves:** an infinite marquee strip; rotated starburst stickers; outlined text that fills on hover; a 3D perspective grid floor in CSS.
- **Gotcha:** outlined text (`-webkit-text-stroke`) on a *variable* font shows overlapping-contour artifacts. Use a static cut (e.g. Archivo Black, or Unbounded static weights) for outlined words.
- **Avoid:** using it for B2B tools; more than 2 neon colors.
- **App / Console:** high-energy moments: a launch announcement, a milestone banner when a project is delivered, event or promotion pages. The preset's own B2B warning above is relaxed here; keep it to that block or page, with any data inside in plain readable rows.

## 12 · Ink & Paper 东方留白
**Vibe:** restraint, breath, calligraphic. Makes Chinese typography the hero.
- **Type:** Noto Serif SC 600–900 for headings (or LXGW WenKai for softness), Noto Sans SC body; Latin in Cormorant Garamond / Newsreader.
- **Palette:** bg rice paper `#F7F4EE` · ink `#1A1A1A` · grey ink `#6E6A63` · rule `#D9D3C7` · accent vermilion seal `#C8102E`
- **Radius:** 0 · **Shadow:** none
- **Layout:** extreme 留白; content offset to one side; vertical text (`writing-mode: vertical-rl`) for section labels; long horizontal rules.
- **Signature moves:** a red square seal (印章) element carrying 2–4 characters; an ink-wash gradient SVG in one corner; slow 800ms fades; Chinese numerals for sections (壹 贰 叁).
- **Avoid:** bright UI colors, rounded cards, dense layouts.
- **App / Console:** brand moments in Chinese: the login splash, about and brand pages, delivery or certificate covers, printed cover sheets. Vertical section labels and the seal are the moves to keep; serif CJK headings need the font confirmed.
