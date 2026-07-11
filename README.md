# Lead Scoring + WhatsApp Outreach Pipeline

**Context:** B2B commercial professional (not a developer) using AI as a copilot to build real business tools. Part of the [Guia Brasileiros na Espanha](https://guiabrasileirosnaespanha.com) ecosystem — a directory and community platform with 97,000+ members serving the Brazilian diaspora in Spain.

## The problem
A raw export from a Brazilian business registry (Oportunidados) contains hundreds of thousands of companies with no indication of which ones are actually a fit for the Guia's advertiser base — professionals serving Brazilians relocating to or living in Spain. Cold-messaging the full list wastes outreach volume and risks WhatsApp account flags; there was no way to separate "worth a message" from "not relevant" at scale.

## Who it's for
B2B community/directory operators who need to convert a large, generic business database into a prioritized, personalized outreach queue — without manually reviewing each record.

## The solution
Two scripts forming a scoring → outreach pipeline:

- **`qualificar_oportunidados.py`** — reads a raw business-registry CSV, classifies each company into a vertical (translator, psychologist, lawyer, accountant, immigration consultant, tech, consulting, education) based on its official activity code (CNAE), then scores it on five signals: has a real mobile number, is based in a state with high Brazilian-diaspora search volume, has "Spain/international" language in its name, has been active 1+ years, and has a registered email. Companies below a minimum score are dropped; the rest are split into two priority batches and given a vertical-specific opening message.
- **`bot_prospeccao.py`** — reads the scored CSV and sends the personalized opening message via WhatsApp (through a self-hosted WAHA instance already running in production), respecting a daily send cap and randomized human-like delays between messages. Supports dry-run mode, batch selection, and automatic 3-day follow-ups for leads that haven't replied.

## Architecture
```
Raw business registry export (CSV)
        │
        ▼
qualificar_oportunidados.py
   │  classify by CNAE → vertical
   │  score: mobile? + priority state? + "Spain" in name? + years active? + has email?
   │  drop low scorers, split into Batch A (score ≥5) / Batch B (score 3-4)
   │  attach a vertical-specific WhatsApp opening message
   ▼
leads_qualificados.csv  (numero_waha, vertical, score, lote, copy_whatsapp, status_envio, ...)
        │
        ▼
bot_prospeccao.py
   │  loop over pending leads in the selected batch
   │  send via WAHA → log outcome → update CSV → human-like randomized delay
   │  daily send cap · dry-run mode · 3-day automatic follow-up
   ▼
WhatsApp (self-hosted WAHA session, already in production)
```

## Stack
Python 3 (standard library only — `csv`, `argparse`, `urllib`, `logging`) · WAHA (self-hosted WhatsApp HTTP API) · CSV-based state, no database

## Time to build
Built in a single session with Claude as a development copilot, as an extension to an already-running WhatsApp automation stack.

## Result
Converts a raw registry of Brazilian businesses into a prioritized, WhatsApp-ready outreach list without manual review, feeding directly into the same WhatsApp infrastructure already used for the Guia's community bot.

## How to use
```bash
# 1. Score and classify a raw export
python3 qualificar_oportunidados.py entrada.csv leads_qualificados.csv

# 2. Send to WhatsApp (requires a running WAHA instance)
export WAHA_API_KEY="your-waha-key"
export N1_WHATSAPP="your-number"   # receives hot-lead summaries
python3 bot_prospeccao.py --lista leads_qualificados.csv --lote A --dry-run   # test first
python3 bot_prospeccao.py --lista leads_qualificados.csv --lote A            # live send
python3 bot_prospeccao.py --lista leads_qualificados.csv --follow-up         # 3-day follow-ups
```
Both `WAHA_API_KEY` and `N1_WHATSAPP` are read from environment variables — no credentials are hardcoded in this repo.

## Roadmap
- [ ] Move state from CSV to a lightweight database to avoid full-file rewrites on every send
- [ ] Add response detection (currently the `resposta` field is manual)
- [ ] Expand `CNAE_VERTICAL` coverage beyond the current 7 verticals

---
*Built with Claude as a development copilot.*
