"""Web propia de cada agencia (19/10/2026, pedido de Daniel):
agencieros.net.ar/a/<nombre-agencia> -- una página pública con todo el stock
DISPONIBLE de la agencia, siempre al día porque lee directo de Stock.

Reglas de privacidad: solo se publican datos de cara al comprador (marca,
modelo, versión, año, km, combustible, caja, precio publicado y fotos).
Nunca costo, gastos, ganancia ni consignante. La agencia tiene que activarla
(opt-in) y puede ocultar autos puntuales desde "Mi web".

Dos rutas:
- GET /a/<slug>        pública (sin login), también en el dominio raíz.
- GET/POST /mi-web/configuracion  la agencia activa su web (configuración); /mi-web = autos que se muestran. Antes: la agencia activa su web, elige el nombre del link y
                       marca qué autos se muestran.
"""
import io
import json
import os
import re
import unicodedata
from datetime import datetime, timedelta
from urllib.parse import quote_plus

from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort, jsonify

from utils.iconos import icono_de_agencia
from utils.antibot import ip_cliente
from database import query, execute, foto_principal, obtener_config_agencia

bp = Blueprint("web_agencia", __name__)

LANDING_URL = os.environ.get("LANDING_URL", "https://agencieros.net.ar").rstrip("/")
APP_URL = os.environ.get("APP_URL", "https://app.agencieros.net.ar").rstrip("/")
RESERVADOS = {"admin", "api", "app", "www", "demo", "configurar", "static", "agencieros"}


def slugify(texto):
    t = unicodedata.normalize("NFKD", str(texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:40]


def _slug_valido(slug):
    return bool(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug or "")) and 3 <= len(slug) <= 40 and slug not in RESERVADOS


COLOR_DEFECTO = "#1f4fa8"
MAX_DESTACADOS = 6
DIAS_NUEVO = 15   # "Recién ingresados": autos cargados en los últimos N días
DIAS_BAJA = 30    # "Bajaron de precio": baja de precio en los últimos N días
VENDE_OPCIONES = ("usados", "0km", "ambos")


def color_valido(c):
    return c if re.fullmatch(r"#[0-9a-fA-F]{6}", c or "") else COLOR_DEFECTO


def _texto_sobre(color):
    """Blanco u oscuro según el brillo del color de acento."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#ffffff" if (0.299 * r + 0.587 * g + 0.114 * b) < 160 else "#111827"


def _pesos(n):
    return "$" + "{:,.0f}".format(n or 0).replace(",", ".")


def _plan_web(plan_txt):
    """Línea de financiación de la tarjeta (03/12/2026): sale del plan que la
    agencia arma en Financiación → Planes (entrega + cuota). Solo si el plan
    está marcado «mostrar en la ficha» y su precio coincide con el publicado."""
    try:
        entrega, cuota, period = (plan_txt or "").split("|")
        entrega, cuota = float(entrega), float(cuota)
    except ValueError:
        return ""
    if entrega <= 0 or cuota <= 0:
        return ""
    cuotas = "cuotas semanales" if period == "semanal" else "cuotas"
    return f"Llevalo con {_pesos(entrega)} y {cuotas} desde {_pesos(cuota)}"


def _cuota_manual_web(entrega, cuota):
    """Línea con la entrega y la cuota cargadas a mano en el auto (03/12/2026)."""
    try:
        entrega, cuota = float(entrega or 0), float(cuota or 0)
    except (TypeError, ValueError):
        return ""
    if cuota <= 0:
        return ""
    if entrega > 0:
        return f"Llevalo con {_pesos(entrega)} y cuotas desde {_pesos(cuota)}"
    return f"Cuotas desde {_pesos(cuota)}"


def _items(agencia_id, slug):
    """Autos a mostrar: disponibles y no ocultados, con solo datos públicos."""
    filas = query(
        """SELECT id, marca, modelo, version, anio, km, combustible, caja, valor_publicado, tipo_carroceria,
                  COALESCE(web_ocultar_precio, 0) AS ocultar_precio, COALESCE(web_destacado, 0) AS destacado,
                  CASE WHEN COALESCE(fecha_ingreso, '') >= date('now', '-%d day') THEN 1 ELSE 0 END AS es_nuevo,
                  CASE WHEN COALESCE(precio_baja_fecha, '') >= date('now', '-%d day')
                            AND COALESCE(precio_anterior, 0) > COALESCE(valor_publicado, 0) AND COALESCE(valor_publicado, 0) > 0
                       THEN 1 ELSE 0 END AS es_baja,
                  precio_anterior, pub_entrega, pub_cuota_desde,
                  (SELECT p.entrega || '|' || p.cuota_final || '|' || p.periodicidad FROM planes_oferta p
                    WHERE p.vehiculo_id = vehiculos.id AND p.mostrar_en_ficha = 1
                      AND ABS(p.precio - COALESCE(vehiculos.valor_publicado, 0)) <= 0.5) AS plan_txt
           FROM vehiculos
           WHERE agencia_id = ? AND estado = 'disponible' AND COALESCE(web_visible, 1) = 1
           ORDER BY id DESC""" % (DIAS_NUEVO, DIAS_BAJA), (agencia_id,))
    items = []
    for v in filas:
        titulo = " ".join(str(x) for x in [v["marca"], v["modelo"]] if x)
        items.append({
            "id": v["id"], "titulo": titulo, "modelo": v["modelo"] or "", "version": v["version"] or "", "marca": v["marca"] or "",
            "anio": v["anio"], "km": v["km"],
            # km == 0 cargado a propósito = 0 Km (km vacío = no se sabe, es usado).
            "cero_km": v["km"] is not None and int(v["km"]) == 0,
            "km_txt": "0 km" if (v["km"] is not None and int(v["km"]) == 0)
                      else (f"{int(v['km']):,} km".replace(",", ".") if v["km"] else ""),
            "combustible": v["combustible"] or "", "caja": v["caja"] or "",
            "precio": 0 if v["ocultar_precio"] else (v["valor_publicado"] or 0),
            "precio_txt": _pesos(v["valor_publicado"]) if (v["valor_publicado"] and not v["ocultar_precio"]) else "Consultar",
            "foto": foto_principal(v["id"]), "destacado": bool(v["destacado"]),
            "nuevo": bool(v["es_nuevo"]),
            # "Bajó de precio" solo si el precio se muestra (si está oculto no se delata la baja).
            "baja": bool(v["es_baja"]) and not v["ocultar_precio"],
            "precio_ant_txt": _pesos(v["precio_anterior"]) if (v["es_baja"] and not v["ocultar_precio"]) else "",
            "ficha": f"{APP_URL}/stock/{v['id']}/ficha?web={slug}",
            "plan": "" if v["ocultar_precio"] else
                    (_cuota_manual_web(v["pub_entrega"], v["pub_cuota_desde"]) or _plan_web(v["plan_txt"])),
        })
    return items


@bp.route("/a/<slug>")
def pagina(slug):
    from routes.stock import _whatsapp_ar, _redes_ordenadas
    ag = query("SELECT id, nombre_agencia, activo, web_activa, web_color, web_vende, web_encabezado FROM agencias WHERE web_slug = ?",
               (slug.lower(),), one=True)
    if not ag or ag["activo"] == 0:
        abort(404)
    es_dueno = session.get("agencia_id") == ag["id"]
    if not ag["web_activa"] and not es_dueno:
        abort(404)
    cfg = _redes_ordenadas(dict(obtener_config_agencia(ag["id"])))
    nombre = cfg.get("nombre_agencia") or ag["nombre_agencia"]
    items = _items(ag["id"], slug.lower())
    numero = _whatsapp_ar(cfg.get("telefono"))
    wa_base = f"https://wa.me/{numero}" if numero else None
    for it in items:
        if wa_base:
            msg = f"Hola! Te escribo por el {it['titulo']} {it['version']} ({it['anio'] or 's/d'}) que vi en tu web."
            it["wa"] = f"{wa_base}?text={quote_plus(msg)}"
    lugar = ", ".join(x for x in [cfg.get("ciudad"), cfg.get("provincia")] if x)
    # Qué vende la agencia manda sobre cómo se arma la web. Sin definir
    # (agencias anteriores): se deduce de los autos cargados, como antes.
    vende = ag["web_vende"] if ag["web_vende"] in VENDE_OPCIONES else None
    if vende == "usados":
        hay_cero, hay_usados = False, True
    elif vende == "0km":
        hay_cero, hay_usados = True, False
    elif vende == "ambos":
        hay_cero, hay_usados = True, True
    else:
        hay_cero, hay_usados = any(i["cero_km"] for i in items), any(not i["cero_km"] for i in items)
    tipo_titulo = ("Autos 0 Km y usados" if (hay_cero and hay_usados) else ("Autos 0 Km" if hay_cero else "Autos usados"))
    og_img = items[0]["foto"] if items else cfg.get("logo_url")
    if og_img and og_img.startswith("/"):
        og_img = APP_URL + og_img
    # Sello «Agenciero Fundador» (19/11/2026): solo si el admin validó a la agencia como fundador de su zona.
    sello_zona = query("SELECT id, nombre FROM zonas WHERE fundador_agencia_id = ? AND fundador_validado_at IS NOT NULL",
                       (ag["id"],), one=True)
    return render_template(
        "web_agencia/pagina.html", ico=icono_de_agencia(ag["id"]), nombre=nombre, cfg=cfg, sello_zona=sello_zona,
        solo_logo=bool(cfg.get("logo_url")) and ag["web_encabezado"] == "solo_logo", lugar=lugar, items=items,
        marcas=sorted({i["marca"] for i in items if i["marca"]}),
        wa_general=(f"{wa_base}?text={quote_plus('Hola! Vi tu web y quiero consultar por un auto.')}" if wa_base else None),
        url_canonica=f"{LANDING_URL}/a/{slug.lower()}", og_img=og_img,
        destacados=[i for i in items if i["destacado"]][:MAX_DESTACADOS], slug=slug.lower(),
        hay_cero=hay_cero, hay_usados=hay_usados, tipo_titulo=tipo_titulo, solo_cero=(hay_cero and not hay_usados),
        n_nuevos=sum(1 for i in items if i["nuevo"]), n_bajas=sum(1 for i in items if i["baja"]),
        dias_nuevo=DIAS_NUEVO, dias_baja=DIAS_BAJA,
        wa_compramos=(f"{wa_base}?text={quote_plus('Hola! Quiero vender mi auto, vi que lo compran en tu web.')}" if wa_base else None),
        color=color_valido(ag["web_color"]), color_txt=_texto_sobre(color_valido(ag["web_color"])),
        vista_previa=(es_dueno and not ag["web_activa"]), activa=bool(ag["web_activa"]),
        icono_propio=bool(cfg.get("logo_url")) and bool(ag["web_activa"]),
    )


def _agencia_con_logo(slug):
    """(agencia, config, ruta del logo) de una web activa; abort(404) si no existe."""
    from routes.stock import _ruta_subida
    ag = query("SELECT id, nombre_agencia, activo, web_activa, web_color FROM agencias WHERE web_slug = ?",
               (slug.lower(),), one=True)
    if not ag or ag["activo"] == 0 or not ag["web_activa"]:
        abort(404)
    cfg = dict(obtener_config_agencia(ag["id"]))
    return ag, cfg, _ruta_subida(cfg.get("logo_url"))


@bp.route("/a/<slug>/icono-<int:px>.png")
def icono(slug, px):
    """Favicon / ícono de app de la agencia, con su logo (si no tiene, el de AGENCIEROS)."""
    from flask import send_file, redirect
    from utils.icono_agencia import png_de_logo
    ag, cfg, ruta = _agencia_con_logo(slug)
    datos = png_de_logo(ruta, px, color_valido(ag["web_color"]))
    if not datos:
        return redirect(url_for("static", filename="icons/icon-agencieros-512.png" if px > 192 else "icons/icon-agencieros-192.png"))
    resp = send_file(io.BytesIO(datos), mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@bp.route("/a/<slug>/manifest.webmanifest")
def manifiesto(slug):
    """Manifiesto de la app instalable de la agencia (nombre, color y logo propios)."""
    ag, cfg, ruta = _agencia_con_logo(slug)
    slug = slug.lower()
    nombre = cfg.get("nombre_agencia") or ag["nombre_agencia"] or "Agencia"
    color = color_valido(ag["web_color"])
    base = f"/a/{slug}"
    datos = {
        "id": base, "name": nombre, "short_name": nombre[:12], "description": f"Autos de {nombre}",
        "start_url": base + "?utm_source=app", "scope": base, "display": "standalone",
        "background_color": "#ffffff", "theme_color": color,
        "icons": [
            {"src": f"{base}/icono-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": f"{base}/icono-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }
    resp = jsonify(datos)
    resp.mimetype = "application/manifest+json"
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


def _agencia_web():
    """Agencia logueada + su fila; None si no hay sesión de agencia."""
    agencia_id = session.get("agencia_id")
    if not agencia_id:
        return None, None
    ag = query("SELECT id, nombre_agencia, web_slug, web_activa, web_color, web_vende, web_encabezado FROM agencias WHERE id = ?", (agencia_id,), one=True)
    return agencia_id, ag


def _sin_agencia():
    flash("Entrá con la cuenta de una agencia para configurar su web.", "error")
    return redirect(url_for("precios.index"))


def _consultas_nuevas(agencia_id):
    return query("SELECT COUNT(*) AS c FROM web_consultas WHERE agencia_id = ? AND estado = 'nuevo' AND tipo IN ('compramos', 'busco')", (agencia_id,), one=True)["c"]


@bp.route("/mi-web/configuracion", methods=["GET", "POST"])
def config():
    """Configuración de la web (menú → Configuración): link, qué vendés, color y publicar.
    Los autos que se muestran se eligen en /mi-web (`autos`) -- separado el 05/11/2026."""
    agencia_id, ag = _agencia_web()
    if not agencia_id:
        return _sin_agencia()
    cfg = obtener_config_agencia(agencia_id)
    sugerido = slugify(cfg.get("nombre_agencia") or ag["nombre_agencia"])
    if request.method == "POST":
        from utils.demo import _es_demo
        if _es_demo(agencia_id):
            flash("En la demo no se puede publicar una web.", "error")
            return redirect(url_for("web_agencia.config"))
        slug = slugify(request.form.get("slug"))
        activa = 1 if request.form.get("activa") else 0
        if not _slug_valido(slug):
            flash("El nombre del link tiene que tener entre 3 y 40 letras o números (se pueden usar guiones), y no ser una palabra reservada.", "error")
            return redirect(url_for("web_agencia.config"))
        otro = query("SELECT id FROM agencias WHERE web_slug = ? AND id <> ?", (slug, agencia_id), one=True)
        if otro:
            flash("Ese nombre de link ya lo usa otra agencia. Probá con otro.", "error")
            return redirect(url_for("web_agencia.config"))
        if activa and not (cfg.get("telefono") or "").strip():
            flash("Antes de activar la web cargá tu WhatsApp comercial en Admin: es el botón para que te consulten.", "error")
            return redirect(url_for("web_agencia.config"))
        vende = request.form.get("vende")
        vende = vende if vende in VENDE_OPCIONES else (ag["web_vende"] if ag["web_vende"] in VENDE_OPCIONES else None)
        if activa and not vende:
            flash("Antes de publicar tu web contanos qué vendés: solo usados, solo 0 Km o ambos. Así la armamos como corresponde.", "error")
            return redirect(url_for("web_agencia.config"))
        color = color_valido(request.form.get("color"))
        encabezado = "solo_logo" if request.form.get("encabezado") == "solo_logo" else "logo_nombre"
        execute("UPDATE agencias SET web_slug = ?, web_activa = ?, web_color = ?, web_vende = ?, web_encabezado = ? WHERE id = ?",
                (slug, activa, color, vende, encabezado, agencia_id))
        flash("Configuración guardada." + (" Tu web ya está publicada." if activa else " Todavía está oculta al público."), "success")
        return redirect(url_for("web_agencia.config"))
    return render_template(
        "web_agencia/config.html", ag=ag, cfg=cfg, sugerido=sugerido,
        landing_url=LANDING_URL, color=color_valido(ag["web_color"]),
        consultas_nuevas=_consultas_nuevas(agencia_id),
        tiene_telefono=bool((cfg.get("telefono") or "").strip()),
    )


@bp.route("/mi-web", methods=["GET", "POST"])
def autos():
    """Autos que se muestran en la web (menú → Día a día → Mi web): cuáles, sin precio, destacados."""
    agencia_id, ag = _agencia_web()
    if not agencia_id:
        return _sin_agencia()
    if request.method == "POST":
        visibles = {int(x) for x in request.form.getlist("visible") if x.isdigit()}
        sin_precio = {int(x) for x in request.form.getlist("sin_precio") if x.isdigit()}
        destacados = [int(x) for x in request.form.getlist("destacado") if x.isdigit()][:MAX_DESTACADOS]
        for v in query("SELECT id FROM vehiculos WHERE agencia_id = ? AND estado = 'disponible'", (agencia_id,)):
            execute("UPDATE vehiculos SET web_visible = ?, web_ocultar_precio = ?, web_destacado = ? WHERE id = ?",
                    (1 if v["id"] in visibles else 0, 1 if v["id"] in sin_precio else 0,
                     1 if v["id"] in destacados else 0, v["id"]))
        flash("Listo: los autos que se muestran quedaron guardados.", "success")
        return redirect(url_for("web_agencia.autos"))
    vehiculos = [dict(v, foto=foto_principal(v["id"])) for v in query(
        """SELECT id, marca, modelo, version, anio, km, valor_publicado, COALESCE(web_visible, 1) AS web_visible,
                  COALESCE(web_ocultar_precio, 0) AS ocultar_precio, COALESCE(web_destacado, 0) AS destacado
           FROM vehiculos WHERE agencia_id = ? AND estado = 'disponible' ORDER BY id DESC""", (agencia_id,))]
    return render_template(
        "web_agencia/autos.html", ag=ag, vehiculos=vehiculos, max_destacados=MAX_DESTACADOS,
        consultas_nuevas=_consultas_nuevas(agencia_id),
    )


# ---------------------------------------------------------------- "Compramos tu auto"

def _limpiar(txt, largo):
    return re.sub(r"\s+", " ", str(txt or "")).strip()[:largo]


@bp.route("/a/<slug>/compramos", methods=["POST"])
def compramos(slug):
    """Formulario público "Compramos tu auto": guarda la consulta para la
    agencia y le avisa por mail. Anti-spam: campo trampa, límite por IP y por
    día. Nunca muestra datos de otras personas."""
    ag = query("SELECT id, nombre_agencia, email, activo, web_activa FROM agencias WHERE web_slug = ?",
               (slug.lower(),), one=True)
    if not ag or ag["activo"] == 0 or not ag["web_activa"]:
        return jsonify({"ok": False, "error": "Esta web no está disponible."}), 404
    f = request.form
    if f.get("sitio"):  # campo trampa: lo completan solo los robots
        return jsonify({"ok": True})
    nombre, tel = _limpiar(f.get("nombre"), 80), re.sub(r"[^\d+ ()\-]", "", _limpiar(f.get("telefono"), 30))
    marca, modelo = _limpiar(f.get("marca"), 40), _limpiar(f.get("modelo"), 60)
    comentario = _limpiar(f.get("comentario"), 500)
    try:
        anio = int(f.get("anio") or 0)
    except ValueError:
        anio = 0
    try:
        km = int(re.sub(r"\D", "", f.get("km") or "") or 0)
    except ValueError:
        km = 0
    if len(nombre) < 2 or len(re.sub(r"\D", "", tel)) < 8 or not marca or not modelo or not (1980 <= anio <= 2030):
        return jsonify({"ok": False, "error": "Completá nombre, teléfono, marca, modelo y año."}), 400
    ip = ip_cliente()  # X-Real-IP / última de X-Forwarded-For (la primera la inventa el cliente)
    por_ip = query("SELECT COUNT(*) AS c FROM web_consultas WHERE ip = ? AND created_at > datetime('now', '-1 hour')", (ip,), one=True)["c"]
    por_dia = query("SELECT COUNT(*) AS c FROM web_consultas WHERE agencia_id = ? AND created_at > datetime('now', '-1 day')", (ag["id"],), one=True)["c"]
    if por_ip >= 3 or por_dia >= 40:
        return jsonify({"ok": False, "error": "Recibimos varias consultas seguidas. Probá de nuevo en un rato o escribinos por WhatsApp."}), 429
    execute("""INSERT INTO web_consultas (agencia_id, tipo, origen, nombre, telefono, marca, modelo, anio, km, comentario, ip)
               VALUES (?, 'compramos', 'form', ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ag["id"], nombre, tel, marca, modelo, anio, km or None, comentario or None, ip))
    try:
        from utils.notificaciones import avisar_agencia
        avisar_agencia(ag["email"], f"Nueva consulta en tu web: quieren vender un {marca} {modelo} {anio}",
                       f"{nombre} ({tel}) quiere vender su {marca} {modelo} {anio}"
                       + (f", {km:,} km".replace(",", ".") if km else "") + "."
                       + (f"\nComentario: {comentario}" if comentario else ""),
                       ruta="/mi-web/consultas")
    except Exception as e:
        print(f"[web_agencia] No se pudo avisar por mail: {e}")
    return jsonify({"ok": True})


def _num(txt, tope=10**10):
    """Número entero desde un texto con puntos, comas o signos; 0 si no hay."""
    try:
        n = int(re.sub(r"\D", "", str(txt or "")) or 0)
    except ValueError:
        n = 0
    return n if n < tope else 0


def _pesos_txt(n):
    return "$" + "{:,.0f}".format(n or 0).replace(",", ".")


@bp.route("/a/<slug>/busco", methods=["POST"])
def busco(slug):
    """Formulario público "Contacto / Busco un auto": qué busca, cuánto puede
    gastar y cómo piensa pagar (contado, entrega + financiación, financiación +
    permuta). Misma bandeja y mismas defensas anti-spam que «Compramos tu auto»."""
    ag = query("SELECT id, nombre_agencia, email, activo, web_activa FROM agencias WHERE web_slug = ?",
               (slug.lower(),), one=True)
    if not ag or ag["activo"] == 0 or not ag["web_activa"]:
        return jsonify({"ok": False, "error": "Esta web no está disponible."}), 404
    f = request.form
    if f.get("sitio"):  # campo trampa
        return jsonify({"ok": True})
    nombre, tel = _limpiar(f.get("nombre"), 80), re.sub(r"[^\d+ ()\-]", "", _limpiar(f.get("telefono"), 30))
    busca = _limpiar(f.get("busca"), 100)
    comentario = _limpiar(f.get("comentario"), 500)
    if len(nombre) < 2 or len(re.sub(r"\D", "", tel)) < 8 or len(busca) < 2:
        return jsonify({"ok": False, "error": "Completá nombre, teléfono y qué auto buscás."}), 400
    monto = _num(f.get("monto"))
    opcion = f.get("pago") if f.get("pago") in ("contado", "fin", "perm") else ""
    pago = [{"contado": "Contado", "fin": "Entrega y financiación", "perm": "Financiación + permuta"}[opcion]] if opcion else []
    perm = opcion == "perm"
    detalle = {"monto": monto or None, "anio": _num(f.get("anio"), 3000) or None, "pago": pago}
    if opcion in ("fin", "perm"):
        detalle["entrega"] = _num(f.get("entrega")) or None
        detalle["cuota"] = _num(f.get("cuota")) or None
    if perm:
        detalle["permuta"] = {
            "marca": _limpiar(f.get("perm_marca"), 40), "modelo": _limpiar(f.get("perm_modelo"), 60),
            "anio": _num(f.get("perm_anio"), 3000) or None, "comb": _limpiar(f.get("perm_comb"), 20),
            "km": _num(f.get("perm_km"), 10**7) or None,
        }
    ip = ip_cliente()
    por_ip = query("SELECT COUNT(*) AS c FROM web_consultas WHERE ip = ? AND created_at > datetime('now', '-1 hour')", (ip,), one=True)["c"]
    por_dia = query("SELECT COUNT(*) AS c FROM web_consultas WHERE agencia_id = ? AND created_at > datetime('now', '-1 day')", (ag["id"],), one=True)["c"]
    if por_ip >= 3 or por_dia >= 40:
        return jsonify({"ok": False, "error": "Recibimos varias consultas seguidas. Probá de nuevo en un rato o escribinos por WhatsApp."}), 429
    execute("""INSERT INTO web_consultas (agencia_id, tipo, origen, nombre, telefono, modelo, comentario, detalle, ip)
               VALUES (?, 'busco', 'form', ?, ?, ?, ?, ?, ?)""",
            (ag["id"], nombre, tel, busca, comentario or None, json.dumps(detalle, ensure_ascii=False), ip))
    try:
        from utils.notificaciones import avisar_agencia
        avisar_agencia(ag["email"], f"Nueva consulta en tu web: {nombre} busca {busca}",
                       f"{nombre} ({tel}) busca: {busca}" + (f" {detalle['anio']}" if detalle.get("anio") else "") + (f", valor del auto {_pesos_txt(monto)}" if monto else "") + "."
                       + (f"\nForma de pago: {', '.join(pago)}" if pago else "")
                       + (f"\nComentario: {comentario}" if comentario else ""),
                       ruta="/mi-web/consultas")
    except Exception as e:
        print(f"[web_agencia] No se pudo avisar por mail: {e}")
    return jsonify({"ok": True})


def _resumen_busco(c):
    """Líneas de texto de una consulta «Busco un auto» para la bandeja."""
    try:
        d = json.loads(c["detalle"] or "{}")
    except ValueError:
        d = {}
    out = []
    if d.get("anio"):
        out.append(f"Año: {d['anio']}")
    if d.get("monto"):
        out.append("Valor del auto: " + _pesos_txt(d["monto"]))
    if d.get("pago"):
        out.append("Pago: " + " / ".join(d["pago"]))
    if d.get("entrega") or d.get("cuota"):
        out.append(" · ".join(x for x in [("Entrega " + _pesos_txt(d["entrega"])) if d.get("entrega") else "",
                                           ("Cuota " + _pesos_txt(d["cuota"])) if d.get("cuota") else ""] if x))
    p = d.get("permuta")
    if p:
        t = " ".join(str(x) for x in [p.get("marca"), p.get("modelo"), p.get("anio")] if x)
        extra = ", ".join(x for x in [p.get("comb"), (f"{p['km']:,} km".replace(",", ".") if p.get("km") else "")] if x)
        out.append("Permuta: " + (t or "sin datos") + (f" ({extra})" if extra else ""))
    return out


ESTADOS = ("nuevo", "contactado", "seguimiento", "cerrado")
ESTADO_TXT = {"nuevo": "Nueva", "contactado": "Contactada", "seguimiento": "En seguimiento", "cerrado": "Cerrada"}


def _hoy_ar():
    return (datetime.utcnow() - timedelta(hours=3)).strftime("%Y-%m-%d")


def _registrar_clic(ag_id, vehiculo, origen):
    """Clic en un botón de WhatsApp de la web o la ficha: queda en la bandeja
    como interés sin datos de contacto. Anónimo, sin mail. Los clics de la
    propia agencia no cuentan; un mismo visitante cuenta una vez por auto cada 6 h."""
    if session.get("agencia_id") == ag_id or session.get("superadmin_id"):
        return
    ip = ip_cliente()  # X-Real-IP / última de X-Forwarded-For (la primera la inventa el cliente)
    vid = vehiculo["id"] if vehiculo else None
    if query("SELECT COUNT(*) AS c FROM web_consultas WHERE ip = ? AND tipo = 'wa_clic' AND created_at > datetime('now', '-1 hour')",
             (ip,), one=True)["c"] >= 30:
        return
    if query("""SELECT 1 FROM web_consultas WHERE ip = ? AND tipo = 'wa_clic' AND agencia_id = ? AND COALESCE(vehiculo_id, 0) = ?
                AND created_at > datetime('now', '-6 hours')""", (ip, ag_id, vid or 0), one=True):
        return
    txt = None
    if vehiculo:
        txt = " ".join(str(x) for x in [vehiculo["marca"], vehiculo["modelo"], vehiculo["version"]] if x)
        if vehiculo["anio"]:
            txt += f" ({vehiculo['anio']})"
    execute("""INSERT INTO web_consultas (agencia_id, tipo, origen, marca, modelo, anio, vehiculo_id, vehiculo_txt, ip)
               VALUES (?, 'wa_clic', ?, ?, ?, ?, ?, ?, ?)""",
            (ag_id, origen, vehiculo["marca"] if vehiculo else None, vehiculo["modelo"] if vehiculo else None,
             vehiculo["anio"] if vehiculo else None, vid, txt, ip))


@bp.route("/clic/<int:vid>", methods=["POST"])
def clic_auto(vid):
    v = query("SELECT id, agencia_id, marca, modelo, version, anio FROM vehiculos WHERE id = ? AND estado = 'disponible'", (vid,), one=True)
    if v:
        try:
            _registrar_clic(v["agencia_id"] or 1, v, "wa_ficha" if request.args.get("o") == "ficha" else "wa_web")
        except Exception as e:
            print(f"[web_agencia] No se pudo registrar el clic: {e}")
    return ("", 204)


@bp.route("/a/<slug>/clic", methods=["POST"])
def clic_web(slug):
    ag = query("SELECT id FROM agencias WHERE web_slug = ? AND activo != 0 AND web_activa = 1", (slug.lower(),), one=True)
    if ag:
        try:
            _registrar_clic(ag["id"], None, "wa_web")
        except Exception as e:
            print(f"[web_agencia] No se pudo registrar el clic: {e}")
    return ("", 204)


@bp.route("/mi-web/consultas")
def consultas():
    """Bandeja simple: quienes quieren vender su auto («Compramos tu auto») y quienes
    dejaron qué auto buscan («Contacto»).
    Dos estados: pendiente y atendida. Los clics de WhatsApp no son tarjetas:
    se ven como contador en cada auto de Stock."""
    from routes.stock import _whatsapp_ar
    agencia_id = session.get("agencia_id")
    if not agencia_id:
        return redirect(url_for("precios.index"))
    ver = "atendidas" if request.args.get("ver") == "atendidas" else "pendientes"
    cuentas = {"pendientes": 0, "atendidas": 0}
    for r in query("SELECT estado, COUNT(*) AS c FROM web_consultas WHERE agencia_id = ? AND tipo IN ('compramos', 'busco') GROUP BY estado", (agencia_id,)):
        cuentas["pendientes" if r["estado"] == "nuevo" else "atendidas"] += r["c"]
    filas = []
    for c in query("SELECT * FROM web_consultas WHERE agencia_id = ? AND tipo IN ('compramos', 'busco') AND estado " + ("!=" if ver == "atendidas" else "=") + " 'nuevo' ORDER BY id DESC LIMIT 200", (agencia_id,)):
        num = _whatsapp_ar(re.sub(r"[^\d]", "", c["telefono"] or ""))
        if c["tipo"] == "busco":
            msg = f"Hola {c['nombre']}! Te escribo por el auto que buscabas ({c['modelo']})."
        else:
            msg = f"Hola {c['nombre']}! Te escribo por tu {c['marca']} {c['modelo']} {c['anio']} que quisiste vender."
        filas.append(dict(c, wa=(f"https://wa.me/{num}?text={quote_plus(msg)}" if num else None),
                          resumen=_resumen_busco(c) if c["tipo"] == "busco" else []))
    return render_template("web_agencia/consultas.html", consultas=filas, ver=ver, cuentas=cuentas)


@bp.route("/mi-web/consultas/<int:cid>/actualizar", methods=["POST"])
def consulta_actualizar(cid):
    agencia_id = session.get("agencia_id")
    if not agencia_id:
        abort(403)
    c = query("SELECT * FROM web_consultas WHERE id = ? AND agencia_id = ?", (cid, agencia_id), one=True)
    if not c:
        abort(404)
    f = request.form
    estado = f.get("estado") if f.get("estado") in ESTADOS else c["estado"]
    nota = _limpiar(f.get("nota"), 500) if "nota" in f else (c["nota"] or "")
    seg = c["seguimiento"] or ""
    if "seguimiento" in f:
        seg = f.get("seguimiento", "").strip()
        seg = seg if re.fullmatch(r"\d{4}-\d{2}-\d{2}", seg) else ""
    if estado == "seguimiento" and not seg:
        seg = (datetime.utcnow() - timedelta(hours=3) + timedelta(days=1)).strftime("%Y-%m-%d")
    if estado == "cerrado":
        seg = ""
    execute("UPDATE web_consultas SET estado = ?, nota = ?, seguimiento = ?, updated_at = datetime('now') WHERE id = ? AND agencia_id = ?",
            (estado, nota or None, seg or None, cid, agencia_id))
    return redirect(url_for("web_agencia.consultas", ver=f.get("ver") or "nuevas", tipo=f.get("tipo") or "todas") + f"#c{cid}")


@bp.route("/mi-web/consultas/<int:cid>/atendida", methods=["POST"])
def consulta_atendida(cid):
    """Compatibilidad con el botón anterior: nuevo <-> contactado."""
    agencia_id = session.get("agencia_id")
    if not agencia_id:
        abort(403)
    execute("UPDATE web_consultas SET estado = CASE estado WHEN 'nuevo' THEN 'contactado' ELSE 'nuevo' END, updated_at = datetime('now') WHERE id = ? AND agencia_id = ?", (cid, agencia_id))
    return redirect(url_for("web_agencia.consultas"))
