#!/usr/bin/env python3
"""
Bot de Prospecção — Guia Brasileiros na Espanha
Marcel Dias — Maio 2026

Lê a lista qualificada (saída do qualificar_oportunidados.py)
e envia mensagens privadas pelo WAHA já em produção no VPS.

Uso no VPS:
  python3 /tmp/bot_prospeccao.py --lista /root/bot/leads_qualificados.csv --lote A

Flags:
  --lista     caminho do CSV qualificado
  --lote      A ou B ou TODOS (default: A)
  --max       máximo de mensagens hoje (default: 20)
  --dry-run   simula sem enviar (para testar)
  --follow-up envia follow-up para leads sem resposta há 3+ dias
"""

import csv
import sys
import os
import time
import random
import argparse
import json
import logging
from datetime import datetime, date, timedelta
import urllib.request
import urllib.error

# ── Config ───────────────────────────────────────────────────────────────
WAHA_URL = "http://localhost:3000"
WAHA_KEY  = os.getenv("WAHA_API_KEY", "")   # set via environment variable
SESSAO    = "default"
N1        = os.getenv("N1_WHATSAPP", "")   # owner's number — receives hot-lead notifications

MAX_MSGS_DIA = 20

# Delays humanos (segundos)
DELAY_OPTS = (
    [(120, 240)] * 7 +   # 70% → 2-4 min
    [(240, 480)] * 2 +   # 20% → 4-8 min
    [(480, 600)] * 1     # 10% → 8-10 min
)

# Follow-up após 3 dias sem resposta
FOLLOW_UP_MSG = (
    "Oi {nome}, tudo bem? Só passando pra saber se ainda faz sentido "
    "conversar sobre o Guia Brasileiros na Espanha."
)

# ── Logging ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("/root/bot/prospeccao.log", encoding="utf-8"),
    ]
)
log = logging.getLogger("prospeccao")

# ── WAHA helpers ─────────────────────────────────────────────────────────

def waha_post(endpoint: str, payload: dict) -> dict:
    url = f"{WAHA_URL}/api/{endpoint}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json", "X-Api-Key": WAHA_KEY},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())

def enviar_mensagem(numero: str, texto: str, dry_run: bool = False) -> bool:
    """Envia mensagem privada via WAHA. Retorna True se ok."""
    chat_id = f"{numero}@c.us"
    if dry_run:
        log.info(f"[DRY-RUN] Para {numero}: {texto[:60]}...")
        return True
    try:
        resp = waha_post(f"sendText", {
            "session": SESSAO,
            "chatId": chat_id,
            "text": texto
        })
        log.info(f"✅ Enviado para {numero} | id={resp.get('id','?')}")
        return True
    except Exception as e:
        log.error(f"❌ Erro ao enviar para {numero}: {e}")
        return False

def notificar_n1(texto: str, dry_run: bool = False):
    if dry_run:
        return
    try:
        waha_post("sendText", {
            "session": SESSAO,
            "chatId": f"{N1}@c.us",
            "text": texto
        })
    except Exception as e:
        log.warning(f"Falha ao notificar N1: {e}")

def status_sessao() -> str:
    try:
        req = urllib.request.Request(
            f"{WAHA_URL}/api/sessions/{SESSAO}",
            headers={"X-Api-Key": WAHA_KEY}
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read())
            return d.get("status", "UNKNOWN")
    except Exception as e:
        return f"ERRO: {e}"

# ── Lógica de envio ──────────────────────────────────────────────────────

def delay_humano():
    min_s, max_s = random.choice(DELAY_OPTS)
    espera = random.uniform(min_s, max_s)
    log.info(f"⏳ Aguardando {espera/60:.1f} minutos...")
    time.sleep(espera)

def carregar_lista(path: str) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        sep = ";" if ";" in f.read(512) else ","
        f.seek(0)
        return list(csv.DictReader(f, delimiter=sep))

def salvar_lista(path: str, rows: list[dict]):
    if not rows:
        return
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)

def contar_enviados_hoje(rows: list[dict]) -> int:
    hoje = date.today().isoformat()
    return sum(1 for r in rows if r.get("data_envio", "").startswith(hoje))

def leads_pendentes(rows: list[dict], lote: str) -> list[dict]:
    validos = []
    for r in rows:
        if r.get("status_envio") != "pendente":
            continue
        if lote != "TODOS" and r.get("lote") != lote:
            continue
        if not r.get("numero_waha") or len(r["numero_waha"]) < 10:
            continue
        validos.append(r)
    return validos

def leads_para_follow_up(rows: list[dict]) -> list[dict]:
    limite = (date.today() - timedelta(days=3)).isoformat()
    result = []
    for r in rows:
        if r.get("status_envio") != "enviado":
            continue
        if r.get("resposta"):  # já respondeu
            continue
        data_env = r.get("data_envio", "")[:10]
        if data_env and data_env <= limite:
            result.append(r)
    return result

# ── Main ─────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lista",     required=True,  help="CSV qualificado")
    parser.add_argument("--lote",      default="A",    help="A, B ou TODOS")
    parser.add_argument("--max",       type=int, default=MAX_MSGS_DIA)
    parser.add_argument("--dry-run",   action="store_true")
    parser.add_argument("--follow-up", action="store_true")
    args = parser.parse_args()

    if not WAHA_KEY:
        log.error("⚠️  WAHA_API_KEY não configurada. Defina a variável de ambiente antes de rodar.")
        sys.exit(1)

    # Verifica sessão WAHA
    status = status_sessao()
    if "WORKING" not in status and not args.dry_run:
        log.error(f"⚠️  Sessão WAHA: {status}. Reconecte antes de enviar.")
        sys.exit(1)
    log.info(f"WAHA status: {status}")

    rows = carregar_lista(args.lista)
    log.info(f"📋 {len(rows)} registros no CSV")

    enviados_hoje = contar_enviados_hoje(rows)
    restante = args.max - enviados_hoje
    if restante <= 0:
        log.info(f"✋ Limite diário atingido ({args.max} msgs). Tente amanhã.")
        return

    if args.follow_up:
        pendentes = leads_para_follow_up(rows)
        modo = "follow-up"
    else:
        pendentes = leads_pendentes(rows, args.lote)
        modo = f"prospecção lote {args.lote}"

    log.info(f"🎯 {len(pendentes)} leads para {modo} | envio hoje: {enviados_hoje}/{args.max}")

    if not pendentes:
        log.info("Nada a enviar.")
        return

    enviados = 0
    for row in pendentes:
        if enviados >= restante:
            log.info(f"✋ Limite diário atingido ({args.max}).")
            break

        numero = row["numero_waha"]
        nome   = row.get("nome_contato", "tudo bem")

        if args.follow_up:
            texto = FOLLOW_UP_MSG.format(nome=nome)
        else:
            texto = row.get("copy_whatsapp", "")

        if not texto:
            log.warning(f"Sem copy para {numero}, pulando.")
            continue

        ok = enviar_mensagem(numero, texto, dry_run=args.dry_run)

        # Atualiza status no CSV
        idx = rows.index(row)
        if ok:
            rows[idx]["status_envio"] = "follow_up" if args.follow_up else "enviado"
            rows[idx]["data_envio"]   = datetime.now().isoformat(timespec="seconds")
            enviados += 1
        else:
            rows[idx]["status_envio"] = "erro"

        # Salva a cada envio (não perder progresso)
        if not args.dry_run:
            salvar_lista(args.lista, rows)

        if enviados < restante and pendentes.index(row) < len(pendentes) - 1:
            delay_humano()

    # Notifica o dono do bot com resumo
    if enviados > 0 and not args.dry_run:
        notificar_n1(
            f"🔔 Bot prospecção Guia\n"
            f"Modo: {modo}\n"
            f"Enviados hoje: {enviados_hoje + enviados}/{args.max}\n"
            f"Pendentes: {len(pendentes) - enviados}"
        )

    log.info(f"✅ Sessão concluída: {enviados} enviados")

if __name__ == "__main__":
    main()
