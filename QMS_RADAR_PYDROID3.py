# -*- coding: utf-8 -*-
"""
QMS NEXT TARGET RADAR V3 - Pydroid 3
Coleta indicadores, sinais sincronizados 10s/30s e resultados em TXT.
Modo SOMENTE LEITURA: nao envia ordens para a IQ Option.
"""

import os
import sys
import time
import getpass
import traceback
from datetime import datetime

ATIVO_PADRAO = "EURUSD"
PERIODOS = (10, 30)
HORIZONTE_RESULTADO = 30
INTERVALO_VERIFICACAO = 2
MINIMO_HISTORICO_POR_DIRECAO = 10

# Parametros equivalentes aos do indicador original
P = {
    "periodo_curto": 8,
    "periodo_medio": 30,
    "periodo_micro": 3,
    "periodo_alvo": 20,
    "periodo_estrutura": 30,
    "sensibilidade": 3,
    "max_candles_alvo": 12,
    "qualidade_minima": 70,
    "rejeicao_minima": 0.15,
    "rejeicao_bloqueio": 0.45,
    "limite_corpo": 0.80,
    "limite_lateral": 65,
    "confianca_minima": 60,
    "diferenca_minima": 10,
}

BASE = os.path.dirname(os.path.abspath(__file__))
ARQ_INDICADORES = os.path.join(BASE, "QMS_indicadores.txt")
ARQ_ENTRADAS = os.path.join(BASE, "QMS_entradas.txt")
ARQ_RESULTADOS = os.path.join(BASE, "QMS_resultados.txt")
ARQ_STATUS = os.path.join(BASE, "QMS_status.txt")


def agora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def gravar(caminho, texto):
    with open(caminho, "a", encoding="utf-8") as f:
        f.write(texto.rstrip() + "\n")


def fmt(v):
    if isinstance(v, float):
        return f"{v:.8f}"
    return str(v)


def media(valores):
    return sum(valores) / len(valores) if valores else 0.0


def maior(valores):
    return max(valores) if valores else 0.0


def menor(valores):
    return min(valores) if valores else 0.0


def avaliar_indicador(candles):
    """
    Recebe candles cronologicos. O ultimo candle recebido deve estar fechado.
    Retorna um dicionario com indicadores e sinal CALL/PUT/SEM_SINAL.
    """
    if len(candles) < 40:
        return None

    o = [float(c["open"]) for c in candles]
    h = [float(c["max"]) for c in candles]
    l = [float(c["min"]) for c in candles]
    c = [float(c["close"]) for c in candles]
    ts = int(candles[-1].get("from", candles[-1].get("to", 0)))
    n = len(c) - 1

    def hi(end, period):
        start = max(0, end - period + 1)
        return maior(h[start:end + 1])

    def lo(end, period):
        start = max(0, end - period + 1)
        return menor(l[start:end + 1])

    def grad(idx, period):
        return (c[idx] - c[idx - period]) / period

    i = n
    curto = grad(i, P["periodo_curto"])
    medio = grad(i, P["periodo_medio"])
    curto_ant = grad(i - 1, P["periodo_curto"])
    curto_ant2 = grad(i - 2, P["periodo_curto"])

    micro_alta = c[i] > c[i - P["periodo_micro"]]
    micro_baixa = c[i] < c[i - P["periodo_micro"]]
    grad_subindo = curto > curto_ant
    grad_caindo = curto < curto_ant
    aceleracao_alta = curto > curto_ant and curto_ant > curto_ant2
    aceleracao_baixa = curto < curto_ant and curto_ant < curto_ant2
    tendencia_alta = curto > 0 and medio > 0
    tendencia_baixa = curto < 0 and medio < 0

    canal_topo = hi(i, 8)
    canal_fundo = lo(i, 8)
    canal_centro = (canal_topo + canal_fundo) / 2

    alvo_superior = hi(i - 1, P["periodo_alvo"])
    alvo_inferior = lo(i - 1, P["periodo_alvo"])
    distancia_alta = alvo_superior - c[i]
    distancia_baixa = c[i] - alvo_inferior
    amplitude_estrutura = hi(i - 1, P["periodo_estrutura"]) - lo(i - 1, P["periodo_estrutura"])

    ranges = [h[j] - l[j] for j in range(i - 5, i)]
    media_range = media(ranges)
    corpo_atual = abs(c[i] - o[i])
    media_corpo = media([abs(c[j] - o[j]) for j in range(i - 3, i)])

    amplitude_anterior = hi(i - 1, 5) - lo(i - 1, 5)
    movimento = abs(c[i] - c[i - 5])
    mercado_lateral = amplitude_anterior > 0 and movimento < amplitude_anterior * (P["limite_lateral"] / 100)

    estado_alta = (not mercado_lateral) and tendencia_alta and grad_subindo
    estado_baixa = (not mercado_lateral) and tendencia_baixa and grad_caindo
    if mercado_lateral:
        estado = "LATERAL"
    elif estado_alta:
        estado = "TENDENCIA_ALTA"
    elif estado_baixa:
        estado = "TENDENCIA_BAIXA"
    else:
        estado = "TRANSICAO"

    amplitude = h[i] - l[i]
    pavio_sup = h[i] - max(o[i], c[i])
    pavio_inf = min(o[i], c[i]) - l[i]
    rejeicao_atual_alta = amplitude > 0 and pavio_sup / amplitude >= P["rejeicao_bloqueio"]
    rejeicao_atual_baixa = amplitude > 0 and pavio_inf / amplitude >= P["rejeicao_bloqueio"]
    rejeicao_favoravel_alta = amplitude > 0 and pavio_sup / amplitude < P["rejeicao_bloqueio"]
    rejeicao_favoravel_baixa = amplitude > 0 and pavio_inf / amplitude < P["rejeicao_bloqueio"]

    progressao_alta = sum([7 if c[i] > c[i-1] else 0,
                           7 if c[i-1] > c[i-2] else 0,
                           6 if c[i-2] > c[i-3] else 0])
    progressao_baixa = sum([7 if c[i] < c[i-1] else 0,
                            7 if c[i-1] < c[i-2] else 0,
                            6 if c[i-2] < c[i-3] else 0])

    acel_alta = (10 if curto > 0 else 0) + (10 if grad_subindo else 0)
    acel_baixa = (10 if curto < 0 else 0) + (10 if grad_caindo else 0)

    corpo_alta = 10 if c[i] > o[i] else 0
    corpo_baixa = 10 if c[i] < o[i] else 0
    if media_corpo > 0 and corpo_atual >= media_corpo * P["limite_corpo"]:
        if c[i] > o[i]:
            corpo_alta += 10
        if c[i] < o[i]:
            corpo_baixa += 10

    rej_alta = 20 if rejeicao_favoravel_alta else 0
    rej_baixa = 20 if rejeicao_favoravel_baixa else 0

    memoria_alta = sum(1 for j in range(i-3, i+1) if c[j] > c[j-1])
    memoria_baixa = sum(1 for j in range(i-3, i+1) if c[j] < c[j-1])
    memoria_q_alta = 20 if memoria_alta >= 3 else (10 if memoria_alta >= 2 else 0)
    memoria_q_baixa = 20 if memoria_baixa >= 3 else (10 if memoria_baixa >= 2 else 0)

    micro_q_alta = progressao_alta + acel_alta + corpo_alta + rej_alta + memoria_q_alta
    micro_q_baixa = progressao_baixa + acel_baixa + corpo_baixa + rej_baixa + memoria_q_baixa

    capacidade_alta = (media_range > 0 and distancia_alta > 0 and
                       distancia_alta <= media_range * P["max_candles_alvo"] and
                       distancia_alta <= amplitude_estrutura)
    capacidade_baixa = (media_range > 0 and distancia_baixa > 0 and
                        distancia_baixa <= media_range * P["max_candles_alvo"] and
                        distancia_baixa <= amplitude_estrutura)

    score_alta = 0
    score_baixa = 0
    score_alta += 25 if tendencia_alta else 0
    score_baixa += 25 if tendencia_baixa else 0
    score_alta += 15 if micro_alta else 0
    score_baixa += 15 if micro_baixa else 0
    score_alta += 15 if grad_subindo else 0
    score_baixa += 15 if grad_caindo else 0
    score_alta += 10 if c[i] > canal_centro else 0
    score_baixa += 10 if c[i] < canal_centro else 0
    score_alta += 10 if c[i] > c[i-1] else 0
    score_baixa += 10 if c[i] < c[i-1] else 0
    score_alta += 15 if capacidade_alta else 0
    score_baixa += 15 if capacidade_baixa else 0
    if not mercado_lateral:
        score_alta += 10
        score_baixa += 10

    alvo_alta_fav = (score_alta >= P["confianca_minima"] and
                     score_alta - score_baixa >= P["diferenca_minima"] and capacidade_alta)
    alvo_baixa_fav = (score_baixa >= P["confianca_minima"] and
                      score_baixa - score_alta >= P["diferenca_minima"] and capacidade_baixa)

    continuidade_alta = (micro_q_alta >= P["qualidade_minima"] and memoria_alta >= 2 and
                         not rejeicao_atual_alta)
    continuidade_baixa = (micro_q_baixa >= P["qualidade_minima"] and memoria_baixa >= 2 and
                           not rejeicao_atual_baixa)

    aprovado_alta = (alvo_alta_fav and continuidade_alta and tendencia_alta and
                     micro_alta and not mercado_lateral)
    aprovado_baixa = (alvo_baixa_fav and continuidade_baixa and tendencia_baixa and
                      micro_baixa and not mercado_lateral)

    amp_ant = h[i-1] - l[i-1]
    pavio_sup_ant = h[i-1] - max(o[i-1], c[i-1])
    pavio_inf_ant = min(o[i-1], c[i-1]) - l[i-1]
    rejeicao_topo = amp_ant > 0 and pavio_sup_ant / amp_ant >= P["rejeicao_minima"]
    rejeicao_fundo = amp_ant > 0 and pavio_inf_ant / amp_ant >= P["rejeicao_minima"]
    topo_local = h[i-1] >= hi(i-2, P["sensibilidade"]) and h[i-1] > h[i]
    fundo_local = l[i-1] <= lo(i-2, P["sensibilidade"]) and l[i-1] < l[i]

    reversao_baixa = topo_local and rejeicao_topo and alvo_baixa_fav and memoria_baixa >= 1
    reversao_alta = fundo_local and rejeicao_fundo and alvo_alta_fav and memoria_alta >= 1

    entrada_alta = aprovado_alta and c[i] > h[i-1] and c[i] > o[i]
    entrada_baixa = aprovado_baixa and c[i] < l[i-1] and c[i] < o[i]

    sinal = "CALL" if entrada_alta else ("PUT" if entrada_baixa else "SEM_SINAL")
    return {
        "timestamp": ts, "preco": c[i], "sinal": sinal, "estado": estado,
        "gradiente_curto": curto, "gradiente_medio": medio,
        "micro_alta": micro_alta, "micro_baixa": micro_baixa,
        "aceleracao_alta": aceleracao_alta, "aceleracao_baixa": aceleracao_baixa,
        "mercado_lateral": mercado_lateral, "canal_topo": canal_topo,
        "canal_fundo": canal_fundo, "alvo_superior": alvo_superior,
        "alvo_inferior": alvo_inferior, "distancia_alta": distancia_alta,
        "distancia_baixa": distancia_baixa, "media_range": media_range,
        "media_corpo": media_corpo, "rejeicao_atual_alta": rejeicao_atual_alta,
        "rejeicao_atual_baixa": rejeicao_atual_baixa,
        "progressao_alta": progressao_alta, "progressao_baixa": progressao_baixa,
        "micro_qualidade_alta": micro_q_alta, "micro_qualidade_baixa": micro_q_baixa,
        "memoria_alta": memoria_alta, "memoria_baixa": memoria_baixa,
        "pontuacao_alta": score_alta, "pontuacao_baixa": score_baixa,
        "capacidade_alta": capacidade_alta, "capacidade_baixa": capacidade_baixa,
        "alvo_alta_favorecido": alvo_alta_fav, "alvo_baixa_favorecido": alvo_baixa_fav,
        "continuidade_alta": continuidade_alta, "continuidade_baixa": continuidade_baixa,
        "reversao_alta": reversao_alta, "reversao_baixa": reversao_baixa,
        "entrada_alta": entrada_alta, "entrada_baixa": entrada_baixa,
    }


def salvar_indicadores(ativo, periodo, d):
    campos = [
        "timestamp", "preco", "sinal", "estado", "gradiente_curto", "gradiente_medio",
        "micro_alta", "micro_baixa", "aceleracao_alta", "aceleracao_baixa",
        "mercado_lateral", "canal_topo", "canal_fundo", "alvo_superior", "alvo_inferior",
        "distancia_alta", "distancia_baixa", "media_range", "media_corpo",
        "rejeicao_atual_alta", "rejeicao_atual_baixa", "progressao_alta", "progressao_baixa",
        "micro_qualidade_alta", "micro_qualidade_baixa", "memoria_alta", "memoria_baixa",
        "pontuacao_alta", "pontuacao_baixa", "capacidade_alta", "capacidade_baixa",
        "alvo_alta_favorecido", "alvo_baixa_favorecido", "continuidade_alta",
        "continuidade_baixa", "reversao_alta", "reversao_baixa", "entrada_alta", "entrada_baixa"
    ]
    if not os.path.exists(ARQ_INDICADORES):
        gravar(ARQ_INDICADORES, "data_hora;ativo;periodo;" + ";".join(campos))
    valores = [agora(), ativo, str(periodo)] + [fmt(d.get(k, "")) for k in campos]
    gravar(ARQ_INDICADORES, ";".join(valores))


def ler_historico():
    stats = {"CALL": [0, 0], "PUT": [0, 0]}
    if not os.path.exists(ARQ_RESULTADOS):
        return stats
    try:
        with open(ARQ_RESULTADOS, "r", encoding="utf-8") as f:
            for linha in f:
                p = linha.strip().split(";")
                if len(p) >= 6 and p[3] in stats:
                    stats[p[3]][0] += 1
                    if p[4] == "WIN":
                        stats[p[3]][1] += 1
    except Exception:
        pass
    return stats


def mostrar_historico():
    s = ler_historico()
    saida = []
    for direcao in ("CALL", "PUT"):
        total, wins = s[direcao]
        taxa = (wins / total * 100) if total else 0
        saida.append(f"{direcao}: {wins}/{total} acertos ({taxa:.1f}%)")
    if s["CALL"][0] >= MINIMO_HISTORICO_POR_DIRECAO and s["PUT"][0] >= MINIMO_HISTORICO_POR_DIRECAO:
        saida.append("HISTORICO MINIMO ATINGIDO: 10 CALL e 10 PUT. Estatisticas historicas disponiveis.")
    else:
        saida.append("Coletando amostra: minimo para estatistica completa = 10 CALL e 10 PUT.")
    return " | ".join(saida)


def obter_preco(api, ativo):
    try:
        candles = api.get_candles(ativo, 1, 2, time.time())
        if candles:
            return float(candles[-1]["close"])
    except Exception:
        pass
    return None


def conectar():
    try:
        from iqoptionapi.stable_api import IQ_Option
    except ImportError:
        print("\nBiblioteca IQ Option nao encontrada.")
        print("No Pydroid 3, abra Pip e instale: iqoptionapi")
        print("Se nao aparecer, tente no terminal:")
        print("pip install git+https://github.com/iqoptionapi/iqoptionapi.git")
        input("\nPressione ENTER para sair...")
        return None

    print("=== QMS RADAR V3 - IQ OPTION ===")
    email = input("E-mail da IQ Option: ").strip()
    try:
        senha = getpass.getpass("Senha da IQ Option: ")
    except Exception:
        senha = input("Senha da IQ Option: ")
    api = IQ_Option(email, senha)
    print("Conectando...")
    ok, motivo = api.connect()
    if not ok:
        print("Falha na conexao:", motivo)
        return None
    print("Conectado com sucesso.")
    escolha = input("Conta [D]emo ou [R]eal? (ENTER = DEMO): ").strip().upper()
    try:
        api.change_balance("REAL" if escolha == "R" else "PRACTICE")
    except Exception:
        pass
    return api


def main():
    print("Arquivos TXT serao salvos nesta pasta:")
    print(BASE)
    ativo = input(f"Ativo (ENTER = {ATIVO_PADRAO}): ").strip().upper() or ATIVO_PADRAO
    api = conectar()
    if api is None:
        return

    if not os.path.exists(ARQ_ENTRADAS):
        gravar(ARQ_ENTRADAS, "data_hora;ativo;direcao;periodo_10s;periodo_30s;preco_entrada;timestamp_10s;timestamp_30s;status")
    if not os.path.exists(ARQ_RESULTADOS):
        gravar(ARQ_RESULTADOS, "data_hora_entrada;data_hora_resultado;ativo;direcao;resultado;preco_entrada;preco_saida;variacao;periodo_avaliacao_segundos")

    ultimos_salvos = {}
    ultima_entrada = None
    pendentes = []
    print("\nRadar iniciado. Para parar, use o botao PARAR do Pydroid ou Ctrl+C.")
    gravar(ARQ_STATUS, f"{agora()} | INICIO | ativo={ativo}")

    try:
        while True:
            if not api.check_connect():
                print("Conexao perdida. Tentando reconectar...")
                try:
                    api.connect()
                except Exception:
                    pass
                time.sleep(3)
                continue

            agora_ts = time.time()
            dados = {}
            for periodo in PERIODOS:
                try:
                    bruto = api.get_candles(ativo, periodo, 80, agora_ts)
                    bruto = sorted(bruto, key=lambda x: x.get("from", 0))
                    # Ignora o candle ainda em formacao.
                    fechados = [x for x in bruto if float(x.get("to", 0)) <= agora_ts]
                    d = avaliar_indicador(fechados)
                    if d:
                        dados[periodo] = d
                        chave = (periodo, d["timestamp"])
                        if ultimos_salvos.get(periodo) != d["timestamp"]:
                            salvar_indicadores(ativo, periodo, d)
                            ultimos_salvos[periodo] = d["timestamp"]
                except Exception as e:
                    print(f"Erro ao ler periodo {periodo}s: {e}")

            # Avalia entradas pendentes quando completar 30 segundos.
            for item in list(pendentes):
                if time.time() >= item["avaliar_em"]:
                    preco_saida = obter_preco(api, ativo)
                    if preco_saida is not None:
                        if item["direcao"] == "CALL":
                            resultado = "WIN" if preco_saida > item["preco"] else ("LOSS" if preco_saida < item["preco"] else "DOJI")
                        else:
                            resultado = "WIN" if preco_saida < item["preco"] else ("LOSS" if preco_saida > item["preco"] else "DOJI")
                        variacao = preco_saida - item["preco"]
                        gravar(ARQ_RESULTADOS, ";".join([
                            item["data"], agora(), ativo, item["direcao"], resultado,
                            fmt(item["preco"]), fmt(preco_saida), fmt(variacao), str(HORIZONTE_RESULTADO)
                        ]))
                        print(f"RESULTADO {item['direcao']}: {resultado} | entrada={item['preco']:.6f} saida={preco_saida:.6f}")
                        print(mostrar_historico())
                    pendentes.remove(item)

            if 10 in dados and 30 in dados:
                d10, d30 = dados[10], dados[30]
                s10, s30 = d10["sinal"], d30["sinal"]
                mesmo_sinal = s10 == s30 and s10 in ("CALL", "PUT")
                # Evita repetir o mesmo par de candles/sinal.
                chave_entrada = (s10, d10["timestamp"], d30["timestamp"])
                if mesmo_sinal and chave_entrada != ultima_entrada:
                    preco = obter_preco(api, ativo)
                    if preco is None:
                        preco = d10["preco"]
                    linha = ";".join([
                        agora(), ativo, s10, str(d10["timestamp"]), str(d30["timestamp"]),
                        fmt(preco), str(d10["timestamp"]), str(d30["timestamp"]), "ABERTA"
                    ])
                    gravar(ARQ_ENTRADAS, linha)
                    pendentes.append({
                        "direcao": s10, "preco": preco, "data": agora(),
                        "avaliar_em": time.time() + HORIZONTE_RESULTADO
                    })
                    ultima_entrada = chave_entrada
                    print(f"\n*** ENTRADA CONFIRMADA {s10} - 10s + 30s ***")
                    print(f"Ativo: {ativo} | Preco de referencia: {preco:.6f}")
                    print(f"Pontuacao 10s: CALL {d10['pontuacao_alta']} / PUT {d10['pontuacao_baixa']}")
                    print(f"Pontuacao 30s: CALL {d30['pontuacao_alta']} / PUT {d30['pontuacao_baixa']}")
                    print("Avaliacao do resultado em 30 segundos.")
                    print(mostrar_historico())

            if dados:
                d10 = dados.get(10)
                d30 = dados.get(30)
                print(
                    f"\r{agora()} | {ativo} | 10s={d10['sinal'] if d10 else '-'} "
                    f"| 30s={d30['sinal'] if d30 else '-'} "
                    f"| Estado 10s={d10['estado'] if d10 else '-'}   ",
                    end="", flush=True
                )
            time.sleep(INTERVALO_VERIFICACAO)

    except KeyboardInterrupt:
        print("\nRadar interrompido pelo usuario.")
    except Exception as e:
        print("\nERRO:", e)
        traceback.print_exc()
        gravar(ARQ_STATUS, f"{agora()} | ERRO | {repr(e)}")
    finally:
        try:
            api.close()
        except Exception:
            pass
        gravar(ARQ_STATUS, f"{agora()} | ENCERRADO")
        print("\nArquivos TXT:")
        print(ARQ_INDICADORES)
        print(ARQ_ENTRADAS)
        print(ARQ_RESULTADOS)


if __name__ == "__main__":
    main()
