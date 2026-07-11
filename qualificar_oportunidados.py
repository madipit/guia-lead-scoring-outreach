#!/usr/bin/env python3
"""
Qualificador de leads — Oportunidados → Guia Brasileiros na Espanha
Marcel Dias — Maio 2026

Uso:
  python3 qualificar_oportunidados.py entrada.csv saida_qualificada.csv

Colunas esperadas do Oportunidados (ajustar se diferente):
  nome, cnpj, telefone, email, cnae, estado, municipio, porte, abertura, nome_fantasia

Saída:
  arquivo CSV com score + vertical + copy_whatsapp selecionado
"""

import csv
import sys
import re
from datetime import datetime, date

# ── Verticais por CNAE ─────────────────────────────────────────────────────
CNAE_VERTICAL = {
    "7490104": ("tradutor", "Tradução"),
    "8630504": ("psicologo", "Psicologia"),
    "6920601": ("contador", "Contabilidade"),
    "6911701": ("advogado", "Advocacia"),
    "7490199": ("imigracao", "Imigração/Consultoria"),
    "6911703": ("advogado", "Advocacia"),   # advocacia empresarial
    "8630503": ("psicologo", "Psicologia"), # terapia ocupacional próximo
}

# CNAEs extras que podem indicar profissional com cliente na Espanha
CNAE_EXTRA = {
    "6204000": ("tecnologia", "TI/Tecnologia"),
    "7020400": ("consultoria", "Consultoria Empresarial"),
    "8599603": ("educacao", "Educação/Cursos"),
}

# ── Estados prioritários (Google Trends brasileiros na Espanha) ────────────
ESTADOS_TOP = {"SP", "RJ", "SC", "GO", "MS", "MT", "MG", "PR"}

# ── Palavras no nome que indicam atuação internacional ──────────────────────
PALAVRAS_ESPANHA = [
    "espanha", "spain", "europa", "europe", "internacional",
    "iberia", "madrid", "barcelona", "ibérica"
]

# ── Copies por vertical ──────────────────────────────────────────────────────
COPIES = {
    "tradutor": (
        "Oi {nome}! Vi que você atua com tradução. "
        "\"Tradutor português espanhol\" tem busca constante no Brasil o ano todo — "
        "são brasileiros na Espanha procurando esse serviço. "
        "Estou criando uma página específica para tradutores no Guia Brasileiros na Espanha. "
        "Quer aparecer lá? Te explico como funciona."
    ),
    "psicologo": (
        "Oi {nome}! Vi que você atua com psicologia. "
        "Tenho um diretório específico para profissionais que atendem a comunidade brasileira na Espanha — "
        "único do nicho, já com anunciante ativo. "
        "Estamos abrindo vagas para psicólogos. Quer dar uma olhada?"
    ),
    "advogado": (
        "Oi {nome}! Vi que você atua com advocacia. "
        "Tenho um diretório específico para a comunidade brasileira na Espanha — "
        "anunciante ativo na área jurídica, vagas abertas. "
        "Planos a partir de €12/mês. Quer conhecer?"
    ),
    "contador": (
        "Oi {nome}! Contador para autônomo é uma das categorias com mais procura "
        "na comunidade brasileira na Espanha. "
        "Tenho vagas abertas no Guia Brasileiros na Espanha. Quer ver?"
    ),
    "imigracao": (
        "Oi {nome}! Vi que você atua com consultoria/imigração. "
        "Tenho um diretório exclusivo para profissionais que atendem brasileiros na Espanha. "
        "Já temos anunciantes ativos e vagas abertas. Quer conhecer?"
    ),
    "tecnologia": (
        "Oi {nome}! Vi que você atua com tecnologia. "
        "Tenho um diretório para profissionais que prestam serviço remoto para a comunidade brasileira na Espanha. "
        "Vagas abertas, planos a partir de €12/mês. Quer dar uma olhada?"
    ),
    "consultoria": (
        "Oi {nome}! Vi que você atua com consultoria. "
        "Tenho um diretório para profissionais que atendem brasileiros na Espanha remotamente. "
        "Vagas abertas. Quer conhecer?"
    ),
    "educacao": (
        "Oi {nome}! Vi que você atua com educação/cursos. "
        "Há bastante procura por aulas e cursos online dentro da comunidade brasileira na Espanha. "
        "Tenho vagas abertas no Guia. Quer ver?"
    ),
}

# ── Funções auxiliares ──────────────────────────────────────────────────────

def limpar_cnae(cnae_raw: str) -> str:
    """Remove pontos, traços, barras do CNAE."""
    return re.sub(r"[.\-/]", "", str(cnae_raw).strip())

def limpar_telefone(tel: str) -> str:
    """Retorna só dígitos."""
    return re.sub(r"\D", "", str(tel))

def e_celular(tel_limpo: str) -> bool:
    """Verifica se parece celular brasileiro (9 dígitos no número local)."""
    # Formato: 55 + DDD(2) + 9 + 8dígitos = 13 dígitos
    # Ou sem 55: DDD(2) + 9 + 8dígitos = 11 dígitos
    if len(tel_limpo) == 13 and tel_limpo.startswith("55"):
        numero_local = tel_limpo[4:]  # remove 55 + DDD
        return numero_local.startswith("9") and len(numero_local) == 9
    if len(tel_limpo) == 11:
        numero_local = tel_limpo[2:]  # remove DDD
        return numero_local.startswith("9") and len(numero_local) == 9
    return False

def formatar_whatsapp(tel_limpo: str) -> str:
    """Formata número para envio WAHA: 5511999999999."""
    if len(tel_limpo) == 11:  # sem código país
        return "55" + tel_limpo
    if len(tel_limpo) == 13 and tel_limpo.startswith("55"):
        return tel_limpo
    return tel_limpo

def anos_ativo(abertura_str: str) -> int:
    """Calcula quantos anos a empresa está ativa."""
    try:
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                dt = datetime.strptime(abertura_str.strip(), fmt)
                return (date.today() - dt.date()).days // 365
            except ValueError:
                continue
    except Exception:
        pass
    return 0

def tem_palavra_espanha(nome: str, nome_fantasia: str) -> bool:
    texto = (nome + " " + nome_fantasia).lower()
    return any(p in texto for p in PALAVRAS_ESPANHA)

def calcular_score(row: dict, vertical: str, celular_ok: bool, estado: str, anos: int) -> int:
    score = 0

    # Celular (WhatsApp provável)
    if celular_ok:
        score += 3

    # Estado prioritário
    if estado.upper() in ESTADOS_TOP:
        score += 3

    # Nome sugere Espanha/internacional
    if tem_palavra_espanha(row.get("nome", ""), row.get("nome_fantasia", "")):
        score += 3

    # Empresa estabelecida
    if anos >= 3:
        score += 2
    elif anos >= 1:
        score += 1

    # Porte MEI/ME (decide sozinho)
    porte = str(row.get("porte", "")).upper()
    if "MEI" in porte or porte in ("ME", "EPP"):
        score += 2

    # Tem email (multi-canal depois)
    if row.get("email", "").strip():
        score += 1

    return score

def get_nome_contato(row: dict) -> str:
    """Pega o melhor nome disponível para personalizar a copy."""
    nf = str(row.get("nome_fantasia", "")).strip()
    if nf and nf.lower() not in ("", "nan", "none"):
        # Pega só primeira palavra para não ficar robótico
        return nf.split()[0].capitalize()
    nome = str(row.get("nome", "")).strip()
    if nome:
        return nome.split()[0].capitalize()
    return "tudo bem"

# ── Main ──────────────────────────────────────────────────────────────────

def processar(input_file: str, output_file: str):
    resultados = []
    descartados = 0
    sem_celular = 0

    with open(input_file, encoding="utf-8-sig", newline="") as f:
        # Detecta separador
        sample = f.read(2048)
        f.seek(0)
        sep = ";" if sample.count(";") > sample.count(",") else ","
        reader = csv.DictReader(f, delimiter=sep)

        # Normaliza nomes das colunas (lowercase, sem espaço)
        fieldnames_orig = reader.fieldnames or []

        for row_orig in reader:
            # Normaliza chaves
            row = {k.strip().lower().replace(" ", "_"): v for k, v in row_orig.items()}

            cnae_limpo = limpar_cnae(row.get("cnae", row.get("cnae_fiscal", "")))

            # Identifica vertical
            vertical = None
            categoria = None
            if cnae_limpo in CNAE_VERTICAL:
                vertical, categoria = CNAE_VERTICAL[cnae_limpo]
            elif cnae_limpo in CNAE_EXTRA:
                vertical, categoria = CNAE_EXTRA[cnae_limpo]
            else:
                descartados += 1
                continue

            # Telefone
            tel_raw = row.get("telefone", row.get("celular", row.get("fone", "")))
            tel_limpo = limpar_telefone(tel_raw)
            celular_ok = e_celular(tel_limpo)
            if not celular_ok:
                sem_celular += 1
                # Mantém mas score vai ser menor

            estado = str(row.get("estado", row.get("uf", ""))).strip().upper()[:2]
            anos = anos_ativo(row.get("abertura", row.get("data_abertura", "")))
            score = calcular_score(row, vertical, celular_ok, estado, anos)

            if score < 3:
                descartados += 1
                continue

            lote = "A" if score >= 5 else "B"
            nome_contato = get_nome_contato(row)
            copy_template = COPIES.get(vertical, COPIES["consultoria"])
            copy_final = copy_template.format(nome=nome_contato)
            numero_waha = formatar_whatsapp(tel_limpo) if (cel_limpo := tel_limpo) else ""

            resultados.append({
                "numero_waha": numero_waha,
                "nome": row.get("nome", ""),
                "nome_fantasia": row.get("nome_fantasia", ""),
                "nome_contato": nome_contato,
                "vertical": vertical,
                "categoria": categoria,
                "estado": estado,
                "municipio": row.get("municipio", row.get("cidade", "")),
                "cnae": cnae_limpo,
                "porte": row.get("porte", ""),
                "anos_ativo": anos,
                "celular_ok": "sim" if celular_ok else "nao",
                "email": row.get("email", ""),
                "score": score,
                "lote": lote,
                "copy_whatsapp": copy_final,
                "status_envio": "pendente",
                "data_envio": "",
                "resposta": "",
            })

    # Ordena: Lote A primeiro, depois por score desc
    resultados.sort(key=lambda x: (0 if x["lote"] == "A" else 1, -x["score"]))

    # Escreve saída
    if not resultados:
        print("⚠️  Nenhum lead qualificado. Verifique os nomes das colunas do CSV.")
        print(f"   Descartados por CNAE: {descartados}")
        print(f"   Sem celular: {sem_celular}")
        return

    with open(output_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=resultados[0].keys(), delimiter=";")
        writer.writeheader()
        writer.writerows(resultados)

    lote_a = sum(1 for r in resultados if r["lote"] == "A")
    lote_b = len(resultados) - lote_a

    print(f"✅ {len(resultados)} leads qualificados → {output_file}")
    print(f"   Lote A (score ≥ 5): {lote_a} leads — abordar primeiro")
    print(f"   Lote B (score 3-4): {lote_b} leads — segunda onda")
    print(f"   Descartados: {descartados} | Sem celular: {sem_celular}")

    # Resumo por vertical
    from collections import Counter
    v_count = Counter(r["vertical"] for r in resultados)
    print("\n   Por vertical:")
    for v, c in v_count.most_common():
        print(f"     {v}: {c}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Uso: python3 qualificar_oportunidados.py entrada.csv saida.csv")
        sys.exit(1)
    processar(sys.argv[1], sys.argv[2])
