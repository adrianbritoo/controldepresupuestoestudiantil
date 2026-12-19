import os
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "cambia-esta-clave-en-produccion")

# --- Base de datos: PostgreSQL si existe DATABASE_URL, si no SQLite local ---
database_url = os.environ.get("DATABASE_URL")
if database_url:
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    # SQLAlchemy 2.1 usa por defecto el driver "psycopg" (v3); forzamos psycopg2
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg2://", 1)
else:
    database_url = "sqlite:///" + os.path.join(BASE_DIR, "gastos.db")

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}

db = SQLAlchemy(app)

CATEGORIAS = ["Transporte", "Alimentación", "Estudios", "Entretenimiento", "Otros"]


class Perfil(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    presupuesto = db.Column(db.Float, nullable=False)
    finalizado = db.Column(db.Boolean, default=False, nullable=False)


class Gasto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    descripcion = db.Column(db.String(200), nullable=False)
    categoria = db.Column(db.String(50), nullable=False)
    monto = db.Column(db.Float, nullable=False)
    creado = db.Column(db.DateTime, default=datetime.utcnow)


with app.app_context():
    db.create_all()


def a_numero(texto):
    """Convierte texto a float (acepta coma decimal). Devuelve None si no es válido."""
    try:
        return float(str(texto).strip().replace(",", "."))
    except (ValueError, TypeError):
        return None


def calcular(perfil, gastos):
    """Pasos 17 a 21 del algoritmo."""
    totales = {c: 0.0 for c in CATEGORIAS}
    total = 0.0
    for g in gastos:
        total += g.monto
        totales[g.categoria if g.categoria in totales else "Otros"] += g.monto

    cantidad = len(gastos)
    saldo = perfil.presupuesto - total
    promedio = total / cantidad if cantidad > 0 else 0.0

    if cantidad > 0:
        mayor = max(totales.values())
        categorias_mayor = [c for c, v in totales.items() if v == mayor]
    else:
        mayor = 0.0
        categorias_mayor = []

    porcentaje = total / perfil.presupuesto * 100

    if porcentaje > 100:
        estado, clase = "Te pasaste del presupuesto", "rojo"
    elif porcentaje > 80:
        estado, clase = "Cuidado, estás cerca del límite", "amarillo"
    else:
        estado, clase = "Buen control de tus gastos", "verde"

    return {
        "total": total,
        "cantidad": cantidad,
        "saldo": saldo,
        "promedio": promedio,
        "totales": totales,
        "categorias_mayor": categorias_mayor,
        "mayor": mayor,
        "porcentaje": porcentaje,
        "estado": estado,
        "clase": clase,
    }


@app.route("/")
def index():
    perfil = Perfil.query.first()
    gastos = Gasto.query.order_by(Gasto.id).all() if perfil else []
    res = calcular(perfil, gastos) if perfil else None
    return render_template(
        "index.html", perfil=perfil, gastos=gastos, res=res, categorias=CATEGORIAS
    )


@app.route("/perfil", methods=["POST"])
def guardar_perfil():
    nombre = request.form.get("nombre", "").strip()
    presupuesto = a_numero(request.form.get("presupuesto"))

    if not nombre:
        flash("Ingresa el nombre del estudiante.", "error")
        return redirect(url_for("index"))
    if presupuesto is None or presupuesto <= 0:
        flash("El presupuesto debe ser mayor a cero", "error")
        return redirect(url_for("index"))

    Gasto.query.delete()
    Perfil.query.delete()
    db.session.add(Perfil(nombre=nombre, presupuesto=presupuesto))
    db.session.commit()
    flash("Presupuesto guardado. ¡Ya puedes registrar tus gastos!", "ok")
    return redirect(url_for("index"))


@app.route("/gasto", methods=["POST"])
def registrar_gasto():
    perfil = Perfil.query.first()
    if not perfil:
        return redirect(url_for("index"))

    descripcion = request.form.get("descripcion", "").strip()
    categoria = request.form.get("categoria", "Otros")
    monto = a_numero(request.form.get("monto"))

    if not descripcion:
        flash("Ingresa la descripción del gasto.", "error")
        return redirect(url_for("index"))
    if monto is None or monto <= 0:
        flash("Monto inválido, ingrese un valor mayor a cero", "error")
        return redirect(url_for("index"))
    if categoria not in CATEGORIAS:
        categoria = "Otros"

    db.session.add(Gasto(descripcion=descripcion, categoria=categoria, monto=monto))
    perfil.finalizado = False
    db.session.commit()

    flash("Gasto registrado correctamente.", "ok")
    if monto > perfil.presupuesto * 0.25:
        flash("Este es un gasto alto", "alerta")
    return redirect(url_for("index"))


@app.route("/finalizar", methods=["POST"])
def finalizar():
    perfil = Perfil.query.first()
    if perfil:
        perfil.finalizado = True
        db.session.commit()
    return redirect(url_for("index") + "#final")


@app.route("/eliminar/<int:gasto_id>", methods=["POST"])
def eliminar(gasto_id):
    gasto = db.session.get(Gasto, gasto_id)
    if gasto:
        db.session.delete(gasto)
        db.session.commit()
        flash("Gasto eliminado.", "ok")
    return redirect(url_for("index"))


@app.route("/reiniciar", methods=["POST"])
def reiniciar():
    Gasto.query.delete()
    Perfil.query.delete()
    db.session.commit()
    flash("Se reinició todo. Ingresa un nuevo presupuesto.", "ok")
    return redirect(url_for("index"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
