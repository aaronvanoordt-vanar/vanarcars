# Garage Turbo

Ecommerce de 10 productos (autos deportivos de alta gama) con un buscador **BM25 escrito desde cero**, sin librerías de búsqueda. Solo Flask y gunicorn.

## Qué hace el buscador

`bm25.py` implementa Okapi BM25 completo:

- **Tokenizador para español**: minúsculas, sin tildes, sin stopwords, con un stemmer mínimo para plurales (`turbos` → `turbo`).
- **IDF suavizado**: `ln(1 + (N - df + 0,5) / (df + 0,5))`, siempre positivo.
- **Saturación y normalización**: `k1 = 1,5` y `b = 0,75`, los valores clásicos.
- **Campos ponderados**: el peso se aplica repitiendo los tokens del campo. Una coincidencia en el nombre cuenta como cuatro; en etiquetas y notas técnicas, como tres; en marca, motor y tracción, como dos; en la descripción, como una.

La ficha de producto reutiliza el mismo índice para los relacionados: usa el propio auto como consulta y toma los tres de mayor puntaje.

Cada resultado muestra su puntaje y los términos que coincidieron, para que se vea por qué quedó donde quedó.

## Estructura

```
app.py                 rutas, carrito en sesión, API JSON
bm25.py                índice y puntuación BM25
data/products.json     los 10 autos
templates/             base, catálogo, ficha, carrito, 404
static/app.css         estilos
render.yaml            despliegue como blueprint
Procfile               alternativa para despliegue manual
```

## Correr en local

```bash
pip install -r requirements.txt
python app.py
# http://localhost:5000
```

## API

| Ruta | Devuelve |
|---|---|
| `GET /api/buscar?q=v10+atmosferico&limite=5` | ranking con puntaje BM25 y términos coincidentes |
| `GET /api/sugerencias?q=turb` | términos del índice que empiezan con el prefijo |

## Desplegar en Render

**Opción A — blueprint (recomendada).** Sube el repositorio a GitHub, entra a Render → *New* → *Blueprint*, apunta al repo y confirma. `render.yaml` ya define el servicio, el build, el start command y genera `SECRET_KEY`.

**Opción B — servicio manual.** Render → *New* → *Web Service*, conecta el repo y usa:

- **Runtime:** Python 3
- **Build command:** `pip install -r requirements.txt`
- **Start command:** `gunicorn app:app --bind 0.0.0.0:$PORT --workers 2`
- **Variable de entorno:** `SECRET_KEY` con cualquier cadena aleatoria (firma las cookies del carrito).

Dos detalles del plan gratuito: el servicio se duerme tras 15 minutos sin tráfico y la primera visita después tarda unos 50 segundos en responder. Y como el carrito vive en la cookie de sesión, sobrevive a los reinicios sin necesidad de base de datos.

## Cambiar el catálogo

Edita `data/products.json`. El índice se construye al arrancar, así que basta con reiniciar el servicio. Si agregas campos nuevos, súmalos al diccionario `PESOS` en `app.py` para que entren al índice.
