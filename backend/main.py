from datetime import datetime, timedelta
import os
import shutil
from typing import List, Optional

from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from jose import jwt
from passlib.context import CryptContext
from pydantic import BaseModel
from sqlalchemy import text

from backend.database import engine

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


# =========================================================
# CONFIGURACIÓN GENERAL
# =========================================================

APP_TITLE = "API Cotizador Fortrex"
APP_VERSION = "1.0.0"
SECRET_KEY = "FORTREX_SECRET_KEY_CAMBIAR"
ALGORITHM = "HS256"
UPLOAD_DIR = "uploads"
PDF_DIR = "pdfs"

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(PDF_DIR, exist_ok=True)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

app = FastAPI(title=APP_TITLE, version=APP_VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/uploads",
    StaticFiles(directory=UPLOAD_DIR),
    name="uploads",
)


# =========================================================
# MODELOS
# =========================================================

class ProductoCreate(BaseModel):
    modelo: str
    marca: str
    descripcion: str = ""
    img: str = ""


class ProductoUpdate(BaseModel):
    modelo: str
    marca: str
    descripcion: str = ""
    img: str = ""


class ClienteCreate(BaseModel):
    ruc: str
    nombre: str
    direccion: str = ""
    correo: str = ""
    telefono: str = ""


class DetalleCotizacionItem(BaseModel):
    tipo: str
    grupo: Optional[str] = None
    categoria: Optional[str] = None
    marca: Optional[str] = None
    modelo: Optional[str] = None
    img: Optional[str] = None
    descripcion: str
    unidad: Optional[str] = None
    cantidad: float
    costo_unitario: float = 0
    costo_total: float = 0
    precio_unitario: float = 0
    precio_total: float = 0


class CotizacionCreate(BaseModel):
    cliente: str
    ruc: str = ""
    proyecto: str = ""
    costo_total: float = 0
    margen: float = 0
    precio_venta: float = 0
    igv: float = 0
    total_final: float = 0
    items: List[DetalleCotizacionItem]


class EstadoUpdate(BaseModel):
    estado: str


class ServicioCreate(BaseModel):
    categoria: str
    descripcion: str
    costo: float


class ServicioCreateConTipo(BaseModel):
    tipo: str
    categoria: str
    descripcion: str
    costo: float


class UsuarioCreate(BaseModel):
    nombre: str
    correo: str
    password: str
    rol: str = "usuario"


class LoginData(BaseModel):
    correo: str
    password: str


TABLAS_SERVICIOS_PERMITIDAS = {
    "materiales_de_instalacion",
    "servicios_varios_sub",
    "epp_epc",
    "mano_de_obra",
    "herramientas",
}


# =========================================================
# UTILIDADES
# =========================================================

def model_to_dict(model):
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


def crear_token(data: dict):
    payload = data.copy()
    payload["exp"] = datetime.utcnow() + timedelta(hours=8)
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def limpiar_nombre_archivo(filename: str) -> str:
    return os.path.basename(filename).replace(" ", "_")


def generar_numero_cotizacion(conn) -> str:
    return conn.execute(text("""
        SELECT
            'COT-' || LPAD(COALESCE(MAX(id) + 1, 1)::TEXT, 5, '0')
        FROM cotizaciones;
    """)).scalar()


# =========================================================
# GENERAL
# =========================================================

@app.get("/")
def inicio():
    return {"mensaje": "API del cotizador funcionando correctamente"}


@app.get("/test-db")
def test_db():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"estado": "Conectado correctamente a PostgreSQL"}
    except Exception as e:
        return {"error": str(e)}


@app.get("/tablas")
def listar_tablas():
    try:
        with engine.connect() as conn:
            resultado = conn.execute(text("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                ORDER BY table_name;
            """))
        return {"tablas": [row[0] for row in resultado]}
    except Exception as e:
        return {"error": str(e)}


# =========================================================
# PRODUCTOS
# =========================================================

@app.get("/productos")
def listar_productos():
    try:
        with engine.connect() as conn:
            resultado = conn.execute(text("""
                SELECT id, modelo, marca, descripcion, img, activo
                FROM productos
                WHERE activo = TRUE
                ORDER BY marca, modelo;
            """))
        return [dict(row._mapping) for row in resultado]
    except Exception as e:
        return {"error": str(e)}


@app.post("/productos")
def crear_producto(data: ProductoCreate):
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO productos (modelo, marca, descripcion, img)
                VALUES (:modelo, :marca, :descripcion, :img);
            """), model_to_dict(data))
        return {"ok": True, "mensaje": "Producto creado correctamente"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.put("/productos/{producto_id}")
def actualizar_producto(producto_id: int, data: ProductoUpdate):
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                UPDATE productos
                SET modelo = :modelo,
                    marca = :marca,
                    descripcion = :descripcion,
                    img = :img
                WHERE id = :id;
            """), {"id": producto_id, **model_to_dict(data)})
        return {"ok": True, "mensaje": "Producto actualizado"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.delete("/productos/{producto_id}")
def eliminar_producto(producto_id: int):
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                UPDATE productos
                SET activo = FALSE
                WHERE id = :id;
            """), {"id": producto_id})
        return {"ok": True, "mensaje": "Producto eliminado"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/marcas")
def obtener_marcas():
    try:
        with engine.connect() as conn:
            resultado = conn.execute(text("""
                SELECT DISTINCT marca
                FROM productos
                WHERE activo = TRUE
                ORDER BY marca;
            """))
        return [row[0] for row in resultado]
    except Exception as e:
        return {"error": str(e)}


@app.get("/productos/{marca}")
def productos_por_marca(marca: str):
    try:
        with engine.connect() as conn:
            resultado = conn.execute(text("""
                SELECT id, modelo, marca, descripcion, img
                FROM productos
                WHERE marca = :marca
                AND activo = TRUE
                ORDER BY modelo;
            """), {"marca": marca})
        return [dict(row._mapping) for row in resultado]
    except Exception as e:
        return {"error": str(e)}


@app.post("/upload-producto")
async def upload_producto(file: UploadFile = File(...)):
    try:
        filename = limpiar_nombre_archivo(file.filename)
        ruta_archivo = os.path.join(UPLOAD_DIR, filename)

        with open(ruta_archivo, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        return {"ok": True, "ruta": f"uploads/{filename}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# =========================================================
# CLIENTES
# =========================================================

@app.get("/clientes")
def listar_clientes():
    try:
        with engine.connect() as conn:
            resultado = conn.execute(text("""
                SELECT ruc, nombre, direccion, correo, telefono
                FROM clientes
                WHERE activo = TRUE
                ORDER BY nombre;
            """))
        return [dict(row._mapping) for row in resultado]
    except Exception as e:
        return {"error": str(e)}


@app.get("/clientes/{ruc}")
def obtener_cliente(ruc: str):
    try:
        with engine.connect() as conn:
            cliente = conn.execute(text("""
                SELECT ruc, nombre, direccion, correo, telefono
                FROM clientes
                WHERE ruc = :ruc;
            """), {"ruc": ruc}).mappings().first()

        if cliente is None:
            return {"ok": False, "error": "Cliente no encontrado"}
        return dict(cliente)
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/clientes")
def crear_cliente(data: ClienteCreate):
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO clientes (ruc, nombre, direccion, correo, telefono)
                VALUES (:ruc, :nombre, :direccion, :correo, :telefono);
            """), model_to_dict(data))
        return {"ok": True, "mensaje": "Cliente creado correctamente"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# =========================================================
# SERVICIOS
# =========================================================

@app.get("/catalogo-servicios")
def catalogo_servicios():
    tablas = {
        "materiales_de_instalacion": "Materiales",
        "servicios_varios_sub": "Servicios Varios",
        "epp_epc": "EPP / EPC",
        "mano_de_obra": "Mano de Obra",
        "herramientas": "Herramientas",
    }

    catalogo = {}

    try:
        with engine.connect() as conn:
            for tabla, nombre in tablas.items():
                resultado = conn.execute(text(f"""
                    SELECT id, categoria, descripcion, costo
                    FROM {tabla}
                    ORDER BY categoria, descripcion;
                """))

                catalogo[tabla] = {
                    "nombre": nombre,
                    "data": [dict(row._mapping) for row in resultado],
                }

        return catalogo
    except Exception as e:
        return {"error": str(e)}


@app.get("/materiales")
def obtener_materiales():
    try:
        with engine.connect() as conn:
            resultado = conn.execute(text("""
                SELECT id, categoria, descripcion, costo
                FROM materiales_de_instalacion
                ORDER BY categoria, descripcion;
            """))
            materiales = [dict(row._mapping) for row in resultado]
        return {"total": len(materiales), "data": materiales}
    except Exception as e:
        return {"error": str(e)}


@app.get("/materiales-agrupados")
def obtener_materiales_agrupados():
    try:
        with engine.connect() as conn:
            resultado = conn.execute(text("""
                SELECT id, categoria, descripcion, costo
                FROM materiales_de_instalacion
                ORDER BY categoria, descripcion;
            """))
            materiales = [dict(row._mapping) for row in resultado]

        agrupado = {}
        for item in materiales:
            categoria = item["categoria"]
            if categoria not in agrupado:
                agrupado[categoria] = []
            agrupado[categoria].append({
                "id": item["id"],
                "descripcion": item["descripcion"],
                "costo": float(item["costo"]),
            })

        return {"total": len(materiales), "categorias": agrupado}
    except Exception as e:
        return {"error": str(e)}


@app.post("/servicios")
def guardar_servicio(data: ServicioCreateConTipo):
    tabla = data.tipo

    if tabla not in TABLAS_SERVICIOS_PERMITIDAS:
        return {"ok": False, "error": "Tipo de servicio no permitido"}

    try:
        with engine.begin() as conn:
            conn.execute(text(f"""
                INSERT INTO {tabla} (categoria, descripcion, costo)
                VALUES (:categoria, :descripcion, :costo);
            """), {
                "categoria": data.categoria,
                "descripcion": data.descripcion,
                "costo": data.costo,
            })
        return {"ok": True, "mensaje": "Servicio creado correctamente"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/servicios-admin/{tabla}")
def crear_servicio(tabla: str, data: ServicioCreate):
    if tabla not in TABLAS_SERVICIOS_PERMITIDAS:
        return {"ok": False, "error": "Tabla no permitida"}

    try:
        with engine.begin() as conn:
            conn.execute(text(f"""
                INSERT INTO {tabla}
                (categoria, descripcion, costo)
                VALUES
                (:categoria, :descripcion, :costo)
            """), {
                "categoria": data.categoria,
                "descripcion": data.descripcion,
                "costo": data.costo
            })

        return {"ok": True, "mensaje": "Servicio creado"}

    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.put("/servicios-admin/{tabla}/{servicio_id}")
def actualizar_servicio(tabla: str, servicio_id: int, data: ServicioCreate):
    if tabla not in TABLAS_SERVICIOS_PERMITIDAS:
        return {"ok": False, "error": "Tabla no permitida"}

    try:
        with engine.begin() as conn:
            conn.execute(text(f"""
                UPDATE {tabla}
                SET categoria = :categoria,
                    descripcion = :descripcion,
                    costo = :costo
                WHERE id = :id;
            """), {
                "id": servicio_id,
                "categoria": data.categoria,
                "descripcion": data.descripcion,
                "costo": data.costo,
            })
        return {"ok": True, "mensaje": "Servicio actualizado"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.delete("/servicios-admin/{tabla}/{servicio_id}")
def eliminar_servicio_admin(tabla: str, servicio_id: int):
    if tabla not in TABLAS_SERVICIOS_PERMITIDAS:
        return {"ok": False, "error": "Tabla no permitida"}

    try:
        with engine.begin() as conn:
            conn.execute(text(f"""
                DELETE FROM {tabla}
                WHERE id = :id;
            """), {"id": servicio_id})
        return {"ok": True, "mensaje": "Servicio eliminado"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# =========================================================
# COTIZACIONES
# =========================================================

@app.post("/cotizaciones")
def guardar_cotizacion(data: CotizacionCreate):
    try:
        with engine.begin() as conn:
            numero = generar_numero_cotizacion(conn)

            cotizacion_id = conn.execute(text("""
                INSERT INTO cotizaciones (
                    numero,
                    cliente,
                    ruc,
                    proyecto,
                    costo_total,
                    margen,
                    precio_venta,
                    igv,
                    total_final
                ) VALUES (
                    :numero,
                    :cliente,
                    :ruc,
                    :proyecto,
                    :costo_total,
                    :margen,
                    :precio_venta,
                    :igv,
                    :total_final
                )
                RETURNING id;
            """), {
                "numero": numero,
                "cliente": data.cliente,
                "ruc": data.ruc,
                "proyecto": data.proyecto,
                "costo_total": data.costo_total,
                "margen": data.margen,
                "precio_venta": data.precio_venta,
                "igv": data.igv,
                "total_final": data.total_final,
            }).scalar()

            for item in data.items:
                item_dict = model_to_dict(item)

                if item_dict["precio_unitario"] == 0:
                    item_dict["precio_unitario"] = item_dict["costo_unitario"]

                if item_dict["precio_total"] == 0:
                    item_dict["precio_total"] = item_dict["costo_total"]

                conn.execute(text("""
                    INSERT INTO detalle_cotizacion (
                        cotizacion_id,
                        tipo,
                        grupo,
                        categoria,
                        marca,
                        modelo,
                        img,
                        descripcion,
                        unidad,
                        cantidad,
                        costo_unitario,
                        costo_total,
                        precio_unitario,
                        precio_total
                    ) VALUES (
                        :cotizacion_id,
                        :tipo,
                        :grupo,
                        :categoria,
                        :marca,
                        :modelo,
                        :img,
                        :descripcion,
                        :unidad,
                        :cantidad,
                        :costo_unitario,
                        :costo_total,
                        :precio_unitario,
                        :precio_total
                    );
                """), {"cotizacion_id": cotizacion_id, **item_dict})

        return {
            "ok": True,
            "mensaje": "Cotización guardada correctamente",
            "id": cotizacion_id,
            "numero": numero,
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/cotizaciones")
def listar_cotizaciones():
    try:
        with engine.connect() as conn:
            resultado = conn.execute(text("""
                SELECT
                    id,
                    numero,
                    cliente,
                    ruc,
                    proyecto,
                    fecha,
                    costo_total,
                    precio_venta,
                    igv,
                    total_final,
                    estado
                FROM cotizaciones
                ORDER BY id DESC;
            """))
        return [dict(row._mapping) for row in resultado]
    except Exception as e:
        return {"error": str(e)}


@app.get("/cotizaciones/{cotizacion_id}")
def obtener_cotizacion(cotizacion_id: int):
    try:
        with engine.connect() as conn:
            cabecera = conn.execute(text("""
                SELECT *
                FROM cotizaciones
                WHERE id = :id;
            """), {"id": cotizacion_id}).mappings().first()

            if cabecera is None:
                return {"ok": False, "error": "Cotización no encontrada"}

            detalle = conn.execute(text("""
                SELECT *
                FROM detalle_cotizacion
                WHERE cotizacion_id = :id
                ORDER BY id;
            """), {"id": cotizacion_id}).mappings().all()

        return {
            "cabecera": dict(cabecera),
            "detalle": [dict(row) for row in detalle],
        }
    except Exception as e:
        return {"error": str(e)}


@app.put("/cotizaciones/{cotizacion_id}")
def actualizar_cotizacion(cotizacion_id: int, data: CotizacionCreate):
    try:
        with engine.begin() as conn:
            existente = conn.execute(text("""
                SELECT id
                FROM cotizaciones
                WHERE id = :id;
            """), {"id": cotizacion_id}).scalar()

            if existente is None:
                return {"ok": False, "error": "Cotización no encontrada"}

            conn.execute(text("""
                UPDATE cotizaciones
                SET cliente = :cliente,
                    ruc = :ruc,
                    proyecto = :proyecto,
                    costo_total = :costo_total,
                    margen = :margen,
                    precio_venta = :precio_venta,
                    igv = :igv,
                    total_final = :total_final
                WHERE id = :id;
            """), {
                "id": cotizacion_id,
                "cliente": data.cliente,
                "ruc": data.ruc,
                "proyecto": data.proyecto,
                "costo_total": data.costo_total,
                "margen": data.margen,
                "precio_venta": data.precio_venta,
                "igv": data.igv,
                "total_final": data.total_final,
            })

            conn.execute(text("""
                DELETE FROM detalle_cotizacion
                WHERE cotizacion_id = :id;
            """), {"id": cotizacion_id})

            for item in data.items:
                item_dict = model_to_dict(item)

                if item_dict["precio_unitario"] == 0:
                    item_dict["precio_unitario"] = item_dict["costo_unitario"]

                if item_dict["precio_total"] == 0:
                    item_dict["precio_total"] = item_dict["costo_total"]

                conn.execute(text("""
                    INSERT INTO detalle_cotizacion (
                        cotizacion_id,
                        tipo,
                        grupo,
                        categoria,
                        marca,
                        modelo,
                        img,
                        descripcion,
                        unidad,
                        cantidad,
                        costo_unitario,
                        costo_total,
                        precio_unitario,
                        precio_total
                    ) VALUES (
                        :cotizacion_id,
                        :tipo,
                        :grupo,
                        :categoria,
                        :marca,
                        :modelo,
                        :img,
                        :descripcion,
                        :unidad,
                        :cantidad,
                        :costo_unitario,
                        :costo_total,
                        :precio_unitario,
                        :precio_total
                    );
                """), {"cotizacion_id": cotizacion_id, **item_dict})

        return {"ok": True, "mensaje": "Cotización actualizada correctamente"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.put("/cotizaciones/{cotizacion_id}/estado")
def actualizar_estado(cotizacion_id: int, data: EstadoUpdate):
    try:
        with engine.begin() as conn:
            conn.execute(text("""
                UPDATE cotizaciones
                SET estado = :estado
                WHERE id = :id;
            """), {"estado": data.estado, "id": cotizacion_id})
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.delete("/cotizaciones/{cotizacion_id}")
def eliminar_cotizacion(cotizacion_id: int):
    try:
        with engine.begin() as conn:
            eliminado = conn.execute(text("""
                DELETE FROM cotizaciones
                WHERE id = :id
                RETURNING id;
            """), {"id": cotizacion_id}).scalar()

        if eliminado is None:
            return {"ok": False, "error": "Cotización no encontrada"}
        return {"ok": True, "mensaje": "Cotización eliminada correctamente"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/cotizaciones/{cotizacion_id}/duplicar")
def duplicar_cotizacion(cotizacion_id: int):
    try:
        with engine.begin() as conn:
            cabecera = conn.execute(text("""
                SELECT *
                FROM cotizaciones
                WHERE id = :id;
            """), {"id": cotizacion_id}).mappings().first()

            if cabecera is None:
                return {"ok": False, "error": "Cotización no encontrada"}

            nuevo_numero = generar_numero_cotizacion(conn)

            nuevo_id = conn.execute(text("""
                INSERT INTO cotizaciones (
                    numero,
                    cliente,
                    ruc,
                    proyecto,
                    costo_total,
                    margen,
                    precio_venta,
                    igv,
                    total_final,
                    estado
                ) VALUES (
                    :numero,
                    :cliente,
                    :ruc,
                    :proyecto,
                    :costo_total,
                    :margen,
                    :precio_venta,
                    :igv,
                    :total_final,
                    'BORRADOR'
                )
                RETURNING id;
            """), {
                "numero": nuevo_numero,
                "cliente": cabecera["cliente"],
                "ruc": cabecera["ruc"],
                "proyecto": cabecera["proyecto"],
                "costo_total": cabecera["costo_total"],
                "margen": cabecera["margen"],
                "precio_venta": cabecera["precio_venta"],
                "igv": cabecera["igv"],
                "total_final": cabecera["total_final"],
            }).scalar()

            conn.execute(text("""
                INSERT INTO detalle_cotizacion (
                    cotizacion_id,
                    tipo,
                    grupo,
                    categoria,
                    marca,
                    modelo,
                    img,
                    descripcion,
                    unidad,
                    cantidad,
                    costo_unitario,
                    costo_total,
                    precio_unitario,
                    precio_total
                )
                SELECT
                    :nuevo_id,
                    tipo,
                    grupo,
                    categoria,
                    marca,
                    modelo,
                    img,
                    descripcion,
                    unidad,
                    cantidad,
                    costo_unitario,
                    costo_total,
                    precio_unitario,
                    precio_total
                FROM detalle_cotizacion
                WHERE cotizacion_id = :id;
            """), {"nuevo_id": nuevo_id, "id": cotizacion_id})

        return {
            "ok": True,
            "mensaje": "Cotización duplicada correctamente",
            "id": nuevo_id,
            "numero": nuevo_numero,
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/detalle-cotizacion")
def guardar_detalle(item: DetalleCotizacionItem):
    return {
        "ok": False,
        "error": "Endpoint deshabilitado. Usa POST /cotizaciones para guardar cabecera y detalle."
    }


@app.get("/detalle-cotizacion/{cotizacion_id}")
def obtener_detalle(cotizacion_id: int):
    try:
        with engine.connect() as conn:
            datos = conn.execute(text("""
                SELECT *
                FROM detalle_cotizacion
                WHERE cotizacion_id = :id
                ORDER BY id;
            """), {"id": cotizacion_id})
        return [dict(row._mapping) for row in datos]
    except Exception as e:
        return {"error": str(e)}


# =========================================================
# PDF
# =========================================================

@app.get("/cotizaciones/{cotizacion_id}/pdf")
def generar_pdf(cotizacion_id: int):
    try:
        with engine.connect() as conn:
            cabecera = conn.execute(text("""
                SELECT *
                FROM cotizaciones
                WHERE id = :id;
            """), {"id": cotizacion_id}).mappings().first()

            detalle = conn.execute(text("""
                SELECT *
                FROM detalle_cotizacion
                WHERE cotizacion_id = :id
                ORDER BY id;
            """), {"id": cotizacion_id}).mappings().all()

        if cabecera is None:
            return {"error": "Cotización no encontrada"}

        archivo = os.path.join(PDF_DIR, f"cotizacion_{cotizacion_id}.pdf")

        doc = SimpleDocTemplate(
            archivo,
            pagesize=A4,
            rightMargin=28,
            leftMargin=28,
            topMargin=18,
            bottomMargin=18,
        )

        styles = getSampleStyleSheet()
        elementos = []
        azul = colors.HexColor("#173B78")

        logo_path = os.path.join(UPLOAD_DIR, "Fortrex-logo.png")

        if os.path.exists(logo_path):
            logo = Image(logo_path, width=6.2 * cm, height=1.8 * cm)
        else:
            logo = Paragraph("<font size='24'><b>Fortrex</b></font>", styles["Normal"])

        header = Table([
            ["", ""],
            [logo, Paragraph(f"<b><u>Nro.: {cabecera['numero']}</u></b>", styles["Normal"])],
        ], colWidths=[10 * cm, 8 * cm])

        header.setStyle(TableStyle([
            ("SPAN", (0, 0), (1, 0)),
            ("BACKGROUND", (0, 0), (1, 0), azul),
            ("HEIGHT", (0, 0), (1, 0), 0.28 * cm),
            ("VALIGN", (0, 1), (-1, 1), "MIDDLE"),
            ("ALIGN", (0, 1), (0, 1), "LEFT"),
            ("ALIGN", (1, 1), (1, 1), "CENTER"),
            ("TOPPADDING", (0, 1), (-1, 1), 12),
            ("BOTTOMPADDING", (0, 1), (-1, 1), 18),
        ]))

        elementos.append(header)
        elementos.append(Spacer(1, 8))

        datos = [
            ["Cliente:", cabecera["cliente"] or ""],
            ["Fecha:", str(cabecera["fecha"])[:10]],
            ["Atención:", ""],
            ["Empresa:", "J&R Technology Solutions SAC - FORTREX"],
            ["RUC:", cabecera["ruc"] or ""],
            ["Referencia:", cabecera["proyecto"] or ""],
        ]

        tabla_datos = Table(datos, colWidths=[2.5 * cm, 13 * cm])
        tabla_datos.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))

        elementos.append(tabla_datos)
        elementos.append(Spacer(1, 12))
        elementos.append(Paragraph(
            "Reciba nuestro más cordial saludo y a la vez presentarles nuestra propuesta técnica y económica.",
            styles["Normal"],
        ))
        elementos.append(Spacer(1, 8))

        data = [["Items", "Código", "Referencia", "Descripción", "Cantidad", "Precio", "Precio Total"]]
        productos = [x for x in detalle if x["tipo"] == "PRODUCTO"]
        servicios = [x for x in detalle if x["tipo"] == "SERVICIO"]

        item_num = 1
        seccion_filas = []

        if productos:
            seccion_filas.append(len(data))
            data.append(["EQUIPOS / LICENCIAS", "", "", "", "", "", ""])

            for p in productos:
                data.append([
                    item_num,
                    p["modelo"] or "",
                    "Equipo",
                    Paragraph(p["descripcion"] or "", styles["Normal"]),
                    int(float(p["cantidad"] or 0)),
                    f"$ {float(p['precio_unitario'] or 0):,.2f}",
                    f"$ {float(p['precio_total'] or 0):,.2f}",
                ])
                item_num += 1

        if servicios:
            seccion_filas.append(len(data))
            data.append(["SERVICIO DE INSTALACIÓN", "", "", "", "", "", ""])

            for s in servicios:
                data.append([
                    item_num,
                    s["grupo"] or "",
                    s["categoria"] or "",
                    Paragraph(s["descripcion"] or "", styles["Normal"]),
                    int(float(s["cantidad"] or 0)),
                    f"$ {float(s['precio_unitario'] or 0):,.2f}",
                    f"$ {float(s['precio_total'] or 0):,.2f}",
                ])
                item_num += 1

        data.append(["", "", "", "Valor de Venta Total", "", "", f"$ {float(cabecera['precio_venta'] or 0):,.2f}"])
        data.append(["", "", "", "IGV", "", "", f"$ {float(cabecera['igv'] or 0):,.2f}"])
        data.append(["", "", "", "Precio de Venta Total", "", "", f"$ {float(cabecera['total_final'] or 0):,.2f}"])

        tabla = Table(
            data,
            colWidths=[1.2 * cm, 2.8 * cm, 2.8 * cm, 8.4 * cm, 1.6 * cm, 2.0 * cm, 2.2 * cm],
            repeatRows=1,
        )

        estilos = [
            ("GRID", (0, 0), (-1, -1), 0.45, colors.black),
            ("BACKGROUND", (0, 0), (-1, 0), azul),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 6.8),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (3, 1), (3, -1), "LEFT"),
            ("SPAN", (0, -3), (5, -3)),
            ("SPAN", (0, -2), (5, -2)),
            ("SPAN", (0, -1), (5, -1)),
            ("FONTNAME", (3, -3), (6, -1), "Helvetica-Bold"),
            ("ALIGN", (3, -3), (6, -1), "RIGHT"),
            ("BACKGROUND", (0, -1), (-1, -1), azul),
            ("TEXTCOLOR", (0, -1), (-1, -1), colors.white),
        ]

        for fila in seccion_filas:
            estilos.extend([
                ("SPAN", (0, fila), (-1, fila)),
                ("BACKGROUND", (0, fila), (-1, fila), azul),
                ("TEXTCOLOR", (0, fila), (-1, fila), colors.white),
                ("FONTNAME", (0, fila), (-1, fila), "Helvetica-Bold"),
                ("ALIGN", (0, fila), (-1, fila), "LEFT"),
            ])

        tabla.setStyle(TableStyle(estilos))
        elementos.append(tabla)
        elementos.append(Spacer(1, 12))

        condiciones_data = [
            ["CONDICIONES COMERCIALES:", ""],
            ["Plazo de entrega", "7 días recibida la Orden de Compra y Anticipo."],
            ["Validez de la oferta", "3 días."],
            ["Forma de Pago", "50% con OC y 50% contra finalización del servicio."],
            ["Garantía", "Equipos e instalación según alcance."],
            ["Precio", "Son en US$ Dólares Americanos."],
            ["Razón Social", "J&R TECHNOLOGY SOLUTIONS S.A.C."],
        ]

        tabla_condiciones = Table(condiciones_data, colWidths=[5.2 * cm, 12 * cm])
        tabla_condiciones.setStyle(TableStyle([
            ("SPAN", (0, 0), (-1, 0)),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))

        elementos.append(tabla_condiciones)
        doc.build(elementos)

        return FileResponse(
            archivo,
            media_type="application/pdf",
            filename=f"cotizacion_{cotizacion_id}.pdf",
        )
    except Exception as e:
        return {"error": str(e)}


# =========================================================
# USUARIOS / LOGIN
# =========================================================

@app.post("/usuarios")
def crear_usuario(data: UsuarioCreate):
    try:
        password_hash = pwd_context.hash(data.password)

        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO usuarios (nombre, correo, password_hash, rol)
                VALUES (:nombre, :correo, :password_hash, :rol);
            """), {
                "nombre": data.nombre,
                "correo": data.correo,
                "password_hash": password_hash,
                "rol": data.rol,
            })

        return {"ok": True, "mensaje": "Usuario creado correctamente"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/usuarios")
def listar_usuarios():
    try:
        with engine.connect() as conn:
            resultado = conn.execute(text("""
                SELECT id, nombre, correo, rol, activo, fecha_creacion
                FROM usuarios
                ORDER BY id DESC;
            """))
        return [dict(row._mapping) for row in resultado]
    except Exception as e:
        return {"error": str(e)}


@app.post("/login")
def login(data: LoginData):
    try:
        with engine.connect() as conn:
            usuario = conn.execute(text("""
                SELECT *
                FROM usuarios
                WHERE correo = :correo
                AND activo = TRUE;
            """), {"correo": data.correo}).mappings().first()

        if usuario is None:
            return {"ok": False, "error": "Usuario no encontrado"}

        if not pwd_context.verify(data.password, usuario["password_hash"]):
            return {"ok": False, "error": "Contraseña incorrecta"}

        token = crear_token({
            "id": usuario["id"],
            "nombre": usuario["nombre"],
            "correo": usuario["correo"],
            "rol": usuario["rol"],
        })

        return {
            "ok": True,
            "token": token,
            "usuario": {
                "id": usuario["id"],
                "nombre": usuario["nombre"],
                "correo": usuario["correo"],
                "rol": usuario["rol"],
            },
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.get("/cotizaciones/{id}")
def obtener_cotizacion(id:int):{
    "cabecera": {},
    "productos": [],
    "servicios": []
}

    