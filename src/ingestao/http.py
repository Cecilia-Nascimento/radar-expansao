"""Cliente HTTP central (spec.md, Seção 2.1 · agents.md, regra 4.3).

TODA chamada às APIs passa por aqui. Este módulo aplica:
- User-Agent próprio (a API do BCB tem indício de bloqueio por cliente);
- timeout;
- retry com espera crescente (5 s, 15 s, 45 s);
- validação: status HTTP 200 E corpo JSON válido (erros podem vir como página HTML);
- registro de cada falha em controle.falha_chamada.
"""

import logging
import time

import requests
import truststore

from src import config
from src.controle import Execucao, registrar_falha

# Usa os certificados do sistema operacional (necessário em redes com inspeção de HTTPS).
truststore.inject_into_ssl()

log = logging.getLogger(__name__)

_sessao = requests.Session()
_sessao.headers.update({"User-Agent": config.USER_AGENT, "Accept": "application/json"})


def chamar_api(execucao: Execucao, fonte: str, recurso: str, url: str) -> tuple[int, object] | None:
    """Chama a URL com retry. Retorna (status_http, json) ou None se todas as tentativas falharem.

    Nunca levanta exceção para falha de rede/API: a falha de uma chamada não derruba o pipeline
    (spec.md, princípio 4 - falha isolada).
    """
    pausa = config.PAUSA_BCB_SEGUNDOS if fonte == "BCB" else config.PAUSA_IBGE_SEGUNDOS

    for tentativa in range(1, config.TENTATIVAS + 1):
        execucao.qtd_chamadas += 1
        status_http = None
        try:
            resposta = _sessao.get(url, timeout=config.TIMEOUT_SEGUNDOS)
            status_http = resposta.status_code
            if status_http != 200:
                raise ValueError(f"status HTTP {status_http}")
            try:
                conteudo = resposta.json()
            except ValueError as erro:
                # Ex.: página HTML do OpenShift com status 200 (exploração, seção C2)
                raise ValueError(f"resposta não é JSON válido: {resposta.text[:200]!r}") from erro
            time.sleep(pausa)
            return status_http, conteudo

        except (requests.RequestException, ValueError) as erro:
            log.warning("Falha %s/%s em %s: %s", tentativa, config.TENTATIVAS, recurso, erro)
            registrar_falha(execucao, fonte, recurso, url, tentativa, status_http, str(erro))
            if tentativa < config.TENTATIVAS:
                time.sleep(config.ESPERAS_RETRY_SEGUNDOS[tentativa - 1])

    execucao.qtd_falhas += 1
    log.error("Desistindo de %s após %s tentativas: %s", recurso, config.TENTATIVAS, url)
    return None
