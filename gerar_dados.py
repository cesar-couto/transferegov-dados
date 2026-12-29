"""Baixa os arquivos abertos do Transferegov e gera dados.json só com os convênios de convenios.json.

Uso: python gerar_dados.py [--dados PASTA]   (--dados usa zips já baixados)
"""
import argparse
import csv
import datetime as dt
import io
import json
import tempfile
import urllib.request
import zipfile

URL = "https://api-publica.transferegov.gestao.gov.br/downloads/dadosgov/"
MEDICOES = "acomp_obras_contratos_medicoes_modulo_empresas"
INICIO = "2026-01-01"

csv.field_size_limit(10**9)


def ler(pasta, nome):
    with zipfile.ZipFile(f"{pasta}/siconv_{nome}.zip") as z:
        with z.open(z.namelist()[0]) as f:
            yield from csv.DictReader(io.TextIOWrapper(f, "utf-8-sig"), delimiter=";")


def numero(texto):
    texto = texto or "0"
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    return float(texto)


def iso(texto):
    return dt.datetime.strptime(texto[:10], "%d/%m/%Y").date().isoformat() if texto else ""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dados")
    pasta = p.parse_args().dados

    if not pasta:
        pasta = tempfile.mkdtemp()
        for nome in ("convenio", "desembolso", "pagamento", MEDICOES):
            print("baixando", nome, flush=True)
            urllib.request.urlretrieve(f"{URL}siconv_{nome}.zip", f"{pasta}/siconv_{nome}.zip")

    with open("convenios.json", encoding="utf-8") as f:
        obras = json.load(f)
    saida = {n: {"saldo": None, "pagamentos": [], "repasses": [], "medicoes": {}}
             for n in obras.values()}

    proposta = {}
    for r in ler(pasta, "convenio"):
        n = r["NR_CONVENIO"]
        if n in saida:
            proposta[r["ID_PROPOSTA"]] = n
            if r["VL_SALDO_CONTA"]:
                saida[n]["saldo"] = numero(r["VL_SALDO_CONTA"])

    # Falha em vez de publicar dados incompletos.
    faltando = set(saida) - set(proposta.values())
    if faltando:
        raise SystemExit(f"Convênio não encontrado: {', '.join(sorted(faltando))}")

    for r in ler(pasta, "pagamento"):
        n = r["NR_CONVENIO"]
        if n in saida and iso(r["DATA_PAG"]) >= INICIO:
            saida[n]["pagamentos"].append([iso(r["DATA_PAG"]), numero(r["VL_PAGO"])])

    for r in ler(pasta, "desembolso"):
        n = r["NR_CONVENIO"]
        if n in saida and iso(r["DATA_DESEMBOLSO"]) >= INICIO:
            saida[n]["repasses"].append([iso(r["DATA_DESEMBOLSO"]), numero(r["VL_DESEMBOLSADO"])])

    for r in ler(pasta, MEDICOES):
        if r["ID_PROPOSTA"] in proposta:
            medicoes = saida[proposta[r["ID_PROPOSTA"]]]["medicoes"]
            medicoes[r["NUMERO_MEDICAO_ACOMPANHAMENTO_OBRA"]] = r["SITUACAO_MEDICAO_ACOMPANHAMENTO_OBRA"]

    for c in saida.values():
        c["pagamentos"].sort()
        c["repasses"].sort()

    with open("dados.json", "w", encoding="utf-8") as f:
        json.dump({"gerado_em": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                   "obras": obras, "convenios": saida}, f, ensure_ascii=False, indent=1)
    print("dados.json gerado")


if __name__ == "__main__":
    main()
