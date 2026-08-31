import json
import os
from pathlib import Path

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from bm25 import BM25Index

BASE_DIR = Path(__file__).parent
DATA_FILE = BASE_DIR / "data" / "products.json"

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "clave-solo-para-desarrollo")

with DATA_FILE.open(encoding="utf-8") as f:
    PRODUCTOS = json.load(f)

POR_SLUG = {p["slug"]: p for p in PRODUCTOS}
POR_ID = {p["id"]: p for p in PRODUCTOS}
CATEGORIAS = sorted({p["categoria"] for p in PRODUCTOS})

# Peso de cada campo en el índice. El nombre pesa cuatro veces más que la
# descripción: una coincidencia en el título casi siempre importa más.
PESOS = {
    "nombre": 4,
    "etiquetas": 3,
    "notas": 3,
    "categoria": 2,
    "marca": 2,
    "motor": 2,
    "traccion": 2,
    "resumen": 2,
    "descripcion": 1,
}

INDICE = BM25Index(PRODUCTOS, PESOS)


def carrito_actual():
    return session.get("carrito", {})


def resumen_carrito():
    carrito = carrito_actual()
    lineas = []
    total = 0.0
    for id_str, cantidad in carrito.items():
        producto = POR_ID.get(int(id_str))
        if not producto:
            continue
        subtotal = producto["precio"] * cantidad
        total += subtotal
        lineas.append(
            {"producto": producto, "cantidad": cantidad, "subtotal": subtotal}
        )
    lineas.sort(key=lambda l: l["producto"]["nombre"])
    unidades = sum(carrito.values())
    return lineas, total, unidades


@app.context_processor
def inyectar_globales():
    _, _, unidades = resumen_carrito()
    return {"unidades_carrito": unidades, "categorias": CATEGORIAS}


@app.route("/")
def index():
    consulta = request.args.get("q", "").strip()
    categoria = request.args.get("categoria", "").strip()

    if consulta:
        resultados = INDICE.buscar(consulta)
    else:
        resultados = [
            {"producto": p, "puntaje": None, "coincidencias": []} for p in PRODUCTOS
        ]

    if categoria:
        resultados = [r for r in resultados if r["producto"]["categoria"] == categoria]

    puntaje_maximo = max(
        (r["puntaje"] for r in resultados if r["puntaje"] is not None), default=0
    )

    return render_template(
        "index.html",
        resultados=resultados,
        consulta=consulta,
        categoria=categoria,
        puntaje_maximo=puntaje_maximo,
        total_catalogo=len(PRODUCTOS),
    )


@app.route("/producto/<slug>")
def producto(slug):
    item = POR_SLUG.get(slug)
    if not item:
        return render_template("404.html"), 404

    # "También te puede interesar": BM25 usando el producto actual como consulta.
    semilla = " ".join(
        [item["nombre"], item["categoria"], " ".join(item["etiquetas"]), " ".join(item["notas"])]
    )
    relacionados = [
        r["producto"]
        for r in INDICE.buscar(semilla, limite=4)
        if r["producto"]["id"] != item["id"]
    ][:3]

    return render_template("producto.html", p=item, relacionados=relacionados)


@app.route("/carrito")
def carrito():
    lineas, total, _ = resumen_carrito()
    return render_template("carrito.html", lineas=lineas, total=total)


@app.route("/carrito/agregar/<int:producto_id>", methods=["POST"])
def agregar(producto_id):
    if producto_id not in POR_ID:
        return redirect(url_for("index"))
    carrito = carrito_actual()
    clave = str(producto_id)
    carrito[clave] = min(carrito.get(clave, 0) + 1, POR_ID[producto_id]["stock"])
    session["carrito"] = carrito
    return redirect(request.referrer or url_for("index"))


@app.route("/carrito/quitar/<int:producto_id>", methods=["POST"])
def quitar(producto_id):
    carrito = carrito_actual()
    clave = str(producto_id)
    if clave in carrito:
        carrito[clave] -= 1
        if carrito[clave] <= 0:
            del carrito[clave]
    session["carrito"] = carrito
    return redirect(url_for("carrito"))


@app.route("/carrito/vaciar", methods=["POST"])
def vaciar():
    session.pop("carrito", None)
    return redirect(url_for("carrito"))


@app.route("/api/buscar")
def api_buscar():
    """Devuelve el ranking con el puntaje BM25 de cada producto."""
    consulta = request.args.get("q", "")
    resultados = INDICE.buscar(consulta, limite=int(request.args.get("limite", 10)))
    return jsonify(
        {
            "consulta": consulta,
            "total": len(resultados),
            "resultados": [
                {
                    "slug": r["producto"]["slug"],
                    "nombre": r["producto"]["nombre"],
                    "precio": r["producto"]["precio"],
                    "puntaje": r["puntaje"],
                    "coincidencias": r["coincidencias"],
                }
                for r in resultados
            ],
        }
    )


@app.route("/api/sugerencias")
def api_sugerencias():
    return jsonify(INDICE.sugerencias(request.args.get("q", "")))


@app.errorhandler(404)
def no_encontrado(_):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 5000)))
