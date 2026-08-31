"""BM25 Okapi implementado desde cero, con tokenizador para español.

No usa librerías externas: solo la biblioteca estándar.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

# Parámetros clásicos de BM25.
K1 = 1.5   # saturación de la frecuencia de término
B = 0.75   # peso de la normalización por longitud del documento

STOPWORDS = {
    "a", "al", "algo", "ante", "aqui", "como", "con", "contra", "cual", "cuando",
    "de", "del", "desde", "donde", "dos", "el", "ella", "ellos", "en", "entre",
    "era", "es", "esa", "ese", "eso", "esta", "este", "esto", "ha", "hasta", "hay",
    "la", "las", "le", "les", "lo", "los", "mas", "me", "mi", "mucho", "muy", "no",
    "nos", "o", "para", "pero", "poco", "por", "porque", "que", "se", "sin", "sobre",
    "solo", "su", "sus", "tan", "te", "tiene", "todo", "tu", "un", "una", "uno",
    "unos", "y", "ya", "and", "for", "the", "with",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes: 'Cajamarca' y 'cajamárca' colapsan igual."""
    texto = texto.lower()
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def raiz(token: str) -> str:
    """Stemmer mínimo para español: quita plurales y algunos sufijos frecuentes.

    Es deliberadamente conservador. Un Snowball completo sería mejor, pero
    esto mantiene el proyecto sin dependencias y cubre 'notas/nota',
    'lavados/lavado', 'chocolates/chocolate'.
    """
    if len(token) > 4:
        for sufijo in ("es", "s"):
            if token.endswith(sufijo) and len(token) - len(sufijo) >= 3:
                return token[: -len(sufijo)]
    return token


def tokenizar(texto: str) -> list[str]:
    tokens = _TOKEN_RE.findall(normalizar(texto))
    return [raiz(t) for t in tokens if t not in STOPWORDS and len(t) > 1]


class BM25Index:
    """Índice invertido con puntuación BM25 y campos ponderados.

    El peso de un campo se aplica repitiendo sus tokens: un término en el
    nombre del producto cuenta como si apareciera 4 veces en el cuerpo.
    """

    def __init__(self, documentos: list[dict], pesos: dict[str, int]):
        self.documentos = documentos
        self.pesos = pesos
        self.tokens_por_doc: list[list[str]] = []
        self.frecuencias: list[Counter] = []
        self.longitudes: list[int] = []
        self.df: Counter = Counter()

        for doc in documentos:
            tokens: list[str] = []
            for campo, peso in pesos.items():
                valor = doc.get(campo, "")
                if isinstance(valor, list):
                    valor = " ".join(valor)
                tokens.extend(tokenizar(str(valor)) * peso)
            self.tokens_por_doc.append(tokens)
            self.frecuencias.append(Counter(tokens))
            self.longitudes.append(len(tokens))
            for token in set(tokens):
                self.df[token] += 1

        self.N = len(documentos)
        self.avgdl = (sum(self.longitudes) / self.N) if self.N else 0.0

    def idf(self, token: str) -> float:
        """IDF con suavizado: siempre positivo, incluso si el término está en todos."""
        df = self.df.get(token, 0)
        return math.log(1 + (self.N - df + 0.5) / (df + 0.5))

    def buscar(self, consulta: str, limite: int | None = None) -> list[dict]:
        terminos = tokenizar(consulta)
        if not terminos:
            return []

        resultados = []
        for i, doc in enumerate(self.documentos):
            frecuencia = self.frecuencias[i]
            dl = self.longitudes[i]
            puntaje = 0.0
            coincidencias: list[str] = []

            for termino in set(terminos):
                f = frecuencia.get(termino, 0)
                if f == 0:
                    continue
                numerador = f * (K1 + 1)
                denominador = f + K1 * (1 - B + B * dl / self.avgdl)
                puntaje += self.idf(termino) * (numerador / denominador)
                coincidencias.append(termino)

            if puntaje > 0:
                resultados.append(
                    {
                        "producto": doc,
                        "puntaje": round(puntaje, 3),
                        "coincidencias": sorted(coincidencias),
                    }
                )

        resultados.sort(key=lambda r: (-r["puntaje"], r["producto"]["nombre"]))
        return resultados[:limite] if limite else resultados

    def sugerencias(self, prefijo: str, limite: int = 6) -> list[str]:
        """Términos del índice que empiezan con el prefijo, por frecuencia."""
        p = normalizar(prefijo)
        if len(p) < 2:
            return []
        candidatos = [(t, df) for t, df in self.df.items() if t.startswith(p)]
        candidatos.sort(key=lambda x: (-x[1], x[0]))
        return [t for t, _ in candidatos[:limite]]
