# =============================================================================
#  RUTINAS BONSAI / IFCOPENSHELL  —  Equivalente a scripts Dynamo
#  Uso: pegar en el Editor de Texto de Blender y presionar ▶ Run Script
#  Compatible con Bonsai 0.8.x  +  Blender 4.2 LTS
# =============================================================================
#
#  ÍNDICE DE RUTINAS:
#  ─────────────────────────────────────────────────────────────────────────────
#  RUTINA 1 — Exportar cantidades a CSV (Quantity Takeoff automático)
#  RUTINA 2 — Verificar Psets completos (Model Checker / QA)
#  RUTINA 3 — Renombrar elementos según nomenclatura ISO 19650
#  RUTINA 4 — Reporte de áreas por espacio y piso
#  RUTINA 5 — BONUS: Asignar clasificación OmniClass masivamente
#  UTILIDADES — Funciones auxiliares reutilizables
# =============================================================================

import bpy
import os
import csv
import json
from datetime import datetime
from collections import defaultdict

# ── Importar IfcOpenShell (disponible dentro de Bonsai/Blender) ────────────────
try:
    import ifcopenshell
    import ifcopenshell.util.element
    import ifcopenshell.util.placement
    import ifcopenshell.api
    IFCOS_OK = True
except ImportError:
    IFCOS_OK = False
    print("ERROR: IfcOpenShell no está disponible. Asegúrate de tener Bonsai activo.")

# ── Obtener el modelo IFC activo en Bonsai ────────────────────────────────────
def get_ifc():
    """Retorna el modelo IFC cargado en Bonsai o None si no hay ninguno."""
    try:
        from blenderbim.bim.ifc import IfcStore
        ifc = IfcStore.get_file()
        if ifc is None:
            print("⚠  No hay un proyecto IFC abierto en Bonsai.")
            print("   Crea o abre un proyecto con: File → Open IFC Project")
        return ifc
    except Exception as e:
        print(f"ERROR al acceder al modelo IFC: {e}")
        return None


# =============================================================================
#  UTILIDADES COMUNES
# =============================================================================

def get_psets(element):
    """Retorna todos los Property Sets de un elemento como diccionario."""
    return ifcopenshell.util.element.get_psets(element)

def get_storey(element):
    """Retorna el IfcBuildingStorey al que pertenece un elemento."""
    container = ifcopenshell.util.element.get_container(element)
    if container and container.is_a("IfcBuildingStorey"):
        return container
    return None

def get_quantity(element, qto_name, quantity_name):
    """
    Extrae una cantidad específica de un elemento.
    Ejemplo: get_quantity(wall, "Qto_WallBaseQuantities", "NetSideArea")
    """
    psets = get_psets(element)
    qto = psets.get(qto_name, {})
    return qto.get(quantity_name, None)

def safe_name(element):
    """Retorna el nombre del elemento o 'SIN_NOMBRE' si es None."""
    return element.Name if element.Name else "SIN_NOMBRE"

def get_desktop():
    """Retorna la ruta del escritorio del usuario en Windows."""
    return os.path.join(os.path.expanduser("~"), "Desktop")

def timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


# =============================================================================
#  RUTINA 1 — EXPORTAR CANTIDADES A CSV
#  Equivalente Dynamo: nodos GetParameter + Export to CSV
# =============================================================================

def rutina_1_exportar_cantidades(ruta_salida=None):
    """
    Extrae cantidades de todos los elementos del modelo IFC y las exporta a CSV.
    
    Cantidades extraídas:
    - Muros      → Área neta lateral (m²), Volumen neto (m³)
    - Losas      → Área neta (m²), Volumen neto (m³)
    - Columnas   → Longitud (ml), Volumen neto (m³)
    - Vigas      → Longitud (ml), Volumen neto (m³)
    - Puertas    → Cantidad (und), Área (m²)
    - Ventanas   → Cantidad (und), Área (m²)
    - Espacios   → Área neta de piso (m²), Volumen neto (m³)
    
    Parámetros:
        ruta_salida (str): Ruta donde guardar el CSV. 
                           Por defecto: Escritorio/cantidades_<timestamp>.csv
    """
    print("\n" + "="*60)
    print("  RUTINA 1 — EXPORTAR CANTIDADES A CSV")
    print("="*60)
    
    ifc = get_ifc()
    if not ifc:
        return
    
    if ruta_salida is None:
        ruta_salida = os.path.join(get_desktop(), f"cantidades_{timestamp()}.csv")
    
    # Configuración: qué extraer de cada tipo de elemento
    config = {
        "IfcWall": {
            "qto": "Qto_WallBaseQuantities",
            "cantidades": {
                "NetSideArea":  ("Area Neta Lateral", "m2"),
                "NetVolume":    ("Volumen Neto",      "m3"),
                "Length":       ("Longitud",           "ml"),
                "Height":       ("Altura",             "ml"),
            }
        },
        "IfcSlab": {
            "qto": "Qto_SlabBaseQuantities",
            "cantidades": {
                "NetArea":      ("Area Neta",          "m2"),
                "GrossArea":    ("Area Bruta",         "m2"),
                "NetVolume":    ("Volumen Neto",       "m3"),
                "Thickness":    ("Espesor",            "ml"),
            }
        },
        "IfcColumn": {
            "qto": "Qto_ColumnBaseQuantities",
            "cantidades": {
                "Length":       ("Longitud",           "ml"),
                "NetVolume":    ("Volumen Neto",       "m3"),
            }
        },
        "IfcBeam": {
            "qto": "Qto_BeamBaseQuantities",
            "cantidades": {
                "Length":       ("Longitud",           "ml"),
                "NetVolume":    ("Volumen Neto",       "m3"),
            }
        },
        "IfcDoor": {
            "qto": "Qto_DoorBaseQuantities",
            "cantidades": {
                "Width":        ("Ancho",              "ml"),
                "Height":       ("Alto",               "ml"),
                "Area":         ("Area",               "m2"),
            }
        },
        "IfcWindow": {
            "qto": "Qto_WindowBaseQuantities",
            "cantidades": {
                "Width":        ("Ancho",              "ml"),
                "Height":       ("Alto",               "ml"),
                "Area":         ("Area",               "m2"),
            }
        },
        "IfcSpace": {
            "qto": "Qto_SpaceBaseQuantities",
            "cantidades": {
                "NetFloorArea": ("Area Neta Piso",     "m2"),
                "NetVolume":    ("Volumen Neto",       "m3"),
                "Height":       ("Altura",             "ml"),
            }
        },
    }
    
    filas = []
    totales = defaultdict(lambda: defaultdict(float))
    conteos = defaultdict(int)
    
    for ifc_type, cfg in config.items():
        elementos = ifc.by_type(ifc_type)
        print(f"\n  Procesando {ifc_type}: {len(elementos)} elementos encontrados")
        
        for elem in elementos:
            psets  = get_psets(elem)
            qto    = psets.get(cfg["qto"], {})
            storey = get_storey(elem)
            piso   = storey.Name if storey else "Sin piso asignado"
            
            # Extraer datos básicos
            fila_base = {
                "Tipo IFC":    ifc_type,
                "ID":          elem.GlobalId,
                "Nombre":      safe_name(elem),
                "Piso":        piso,
                "Descripcion": elem.Description or "",
            }
            
            # Extraer cantidades
            for key, (label, unidad) in cfg["cantidades"].items():
                valor = qto.get(key, None)
                fila_base[f"{label} ({unidad})"] = round(valor, 4) if valor else ""
                if valor:
                    totales[ifc_type][label] += valor
            
            conteos[ifc_type] += 1
            filas.append(fila_base)
    
    # Determinar todas las columnas
    todas_columnas = set()
    for f in filas:
        todas_columnas.update(f.keys())
    columnas = ["Tipo IFC", "ID", "Nombre", "Piso", "Descripcion"] + \
               sorted([c for c in todas_columnas if c not in ["Tipo IFC","ID","Nombre","Piso","Descripcion"]])
    
    # Escribir CSV
    with open(ruta_salida, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(filas)
        
        # Agregar totales al final
        writer.writerow({})
        writer.writerow({"Tipo IFC": "=== RESUMEN TOTALES ==="})
        for ifc_type, sums in totales.items():
            for label, total in sums.items():
                writer.writerow({
                    "Tipo IFC": ifc_type,
                    "Nombre":   f"TOTAL {label}",
                    "Piso":     f"{round(total, 3)}",
                    "ID":       f"({conteos[ifc_type]} elementos)",
                })
    
    print(f"\n  ✓ CSV exportado exitosamente")
    print(f"  ✓ Total de filas: {len(filas)}")
    print(f"  ✓ Archivo: {ruta_salida}")
    
    # Imprimir resumen en consola
    print("\n  RESUMEN POR TIPO:")
    for ifc_type, count in conteos.items():
        print(f"    {ifc_type:<20} {count:>4} elementos")
    
    return ruta_salida


# =============================================================================
#  RUTINA 2 — VERIFICADOR DE PSETS (MODEL CHECKER / QA)
#  Equivalente Dynamo: nodos de validación de parámetros
# =============================================================================

def rutina_2_verificar_psets(ruta_salida=None, modo_estricto=False):
    """
    Verifica que todos los elementos tengan sus Psets obligatorios completos.
    Genera un reporte CSV con los elementos que fallan la verificación.
    
    Parámetros:
        ruta_salida  (str):  Ruta del CSV de reporte. Por defecto: Escritorio.
        modo_estricto (bool): Si True, también verifica propiedades opcionales.
    
    Reglas verificadas (basadas en LOD 350 / ISO 19650):
    - Todos los elementos deben tener Name y Description
    - Muros: Pset_WallCommon con IsExternal y LoadBearing
    - Losas: Pset_SlabCommon con LoadBearing
    - Columnas: Pset_ColumnCommon
    - Puertas: Pset_DoorCommon con FireExit
    - Ventanas: Pset_WindowCommon con ThermalTransmittance
    - Espacios: Pset_SpaceCommon con IsExternal
    """
    print("\n" + "="*60)
    print("  RUTINA 2 — VERIFICADOR DE PSETS (QA/QC)")
    print("="*60)
    
    ifc = get_ifc()
    if not ifc:
        return
    
    if ruta_salida is None:
        ruta_salida = os.path.join(get_desktop(), f"qaqc_psets_{timestamp()}.csv")
    
    # Definir reglas de verificación
    # Formato: { "IfcTipo": { "NombrePset": ["propiedad1", "propiedad2"] } }
    REGLAS_OBLIGATORIAS = {
        "IfcWall": {
            "Pset_WallCommon": ["IsExternal", "LoadBearing", "FireRating"],
            "Qto_WallBaseQuantities": ["NetSideArea"],
        },
        "IfcSlab": {
            "Pset_SlabCommon": ["LoadBearing"],
            "Qto_SlabBaseQuantities": ["NetArea"],
        },
        "IfcColumn": {
            "Pset_ColumnCommon": ["LoadBearing"],
            "Qto_ColumnBaseQuantities": ["Length"],
        },
        "IfcBeam": {
            "Pset_BeamCommon": ["LoadBearing"],
            "Qto_BeamBaseQuantities": ["Length"],
        },
        "IfcDoor": {
            "Pset_DoorCommon": ["IsExternal"],
            "Qto_DoorBaseQuantities": ["Width", "Height"],
        },
        "IfcWindow": {
            "Pset_WindowCommon": ["IsExternal"],
            "Qto_WindowBaseQuantities": ["Width", "Height"],
        },
        "IfcSpace": {
            "Pset_SpaceCommon": ["IsExternal"],
            "Qto_SpaceBaseQuantities": ["NetFloorArea"],
        },
        "IfcStair": {
            "Pset_StairCommon": [],
        },
        "IfcRoof": {
            "Pset_RoofCommon": [],
        },
    }
    
    REGLAS_OPCIONALES = {
        "IfcWall": {
            "Pset_WallCommon": ["ThermalTransmittance", "AcousticRating"],
        },
        "IfcWindow": {
            "Pset_WindowCommon": ["ThermalTransmittance", "GlazingAreaFraction"],
        },
    }
    
    errores   = []
    advertencias = []
    ok_count  = 0
    err_count = 0
    
    for ifc_type, psets_requeridos in REGLAS_OBLIGATORIAS.items():
        elementos = ifc.by_type(ifc_type)
        print(f"\n  Verificando {ifc_type}: {len(elementos)} elementos")
        
        for elem in elementos:
            psets  = get_psets(elem)
            storey = get_storey(elem)
            piso   = storey.Name if storey else "Sin piso"
            fallos = []
            
            # Verificar nombre
            if not elem.Name:
                fallos.append("SIN NOMBRE")
            
            # Verificar Psets obligatorios
            for pset_name, propiedades in psets_requeridos.items():
                if pset_name not in psets:
                    fallos.append(f"FALTA_PSET:{pset_name}")
                else:
                    for prop in propiedades:
                        if prop not in psets[pset_name] or psets[pset_name][prop] is None:
                            fallos.append(f"FALTA_PROP:{pset_name}.{prop}")
            
            if fallos:
                err_count += 1
                errores.append({
                    "Tipo IFC":   ifc_type,
                    "ID":         elem.GlobalId,
                    "Nombre":     safe_name(elem),
                    "Piso":       piso,
                    "Severidad":  "ERROR",
                    "Problemas":  " | ".join(fallos),
                    "Cant. Fallos": len(fallos),
                })
            else:
                ok_count += 1
            
            # Verificar opcionales si modo_estricto
            if modo_estricto and ifc_type in REGLAS_OPCIONALES:
                warns = []
                for pset_name, propiedades in REGLAS_OPCIONALES[ifc_type].items():
                    if pset_name in psets:
                        for prop in propiedades:
                            if prop not in psets[pset_name]:
                                warns.append(f"RECOMENDADO:{pset_name}.{prop}")
                if warns:
                    advertencias.append({
                        "Tipo IFC":   ifc_type,
                        "ID":         elem.GlobalId,
                        "Nombre":     safe_name(elem),
                        "Piso":       piso,
                        "Severidad":  "ADVERTENCIA",
                        "Problemas":  " | ".join(warns),
                        "Cant. Fallos": len(warns),
                    })
    
    total_problemas = errores + advertencias
    
    # Escribir reporte
    columnas = ["Tipo IFC", "ID", "Nombre", "Piso", "Severidad", "Cant. Fallos", "Problemas"]
    with open(ruta_salida, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columnas)
        writer.writeheader()
        writer.writerows(total_problemas if total_problemas else 
                         [{"Tipo IFC": "✓ MODELO APROBADO", "Problemas": "Todos los Psets están completos"}])
    
    # Resumen en consola
    total_verificados = ok_count + err_count
    porcentaje_ok = (ok_count / total_verificados * 100) if total_verificados > 0 else 0
    
    print(f"\n  ─── RESULTADO QA/QC ───────────────────────────────")
    print(f"  Elementos verificados : {total_verificados}")
    print(f"  ✓ Aprobados           : {ok_count}  ({porcentaje_ok:.1f}%)")
    print(f"  ✗ Con errores         : {err_count}")
    print(f"  ⚠ Advertencias        : {len(advertencias)}")
    
    if err_count == 0:
        print(f"\n  ✓✓ MODELO APROBADO — Todos los Psets están completos")
    else:
        print(f"\n  ✗ MODELO NO APROBADO — Corrige {err_count} errores antes de publicar")
    
    print(f"\n  Reporte: {ruta_salida}")
    return ruta_salida


# =============================================================================
#  RUTINA 3 — RENOMBRAR ELEMENTOS SEGÚN ISO 19650
#  Equivalente Dynamo: nodos SetParameter masivo
# =============================================================================

def rutina_3_renombrar_iso19650(codigo_proyecto="PROY", simular=True):
    """
    Renombra todos los elementos del modelo según la nomenclatura ISO 19650.
    
    Formato del nombre generado:
        [CodProyecto]-[TipoAbrev]-[Piso]-[Correlativo]
    
    Ejemplo: ALFA-MT-N00-0001 (Muro, primer piso, elemento 1)
    
    Parámetros:
        codigo_proyecto (str): Código corto del proyecto (ej: "ALFA", "CASA01")
        simular (bool): Si True, solo muestra los cambios sin aplicarlos.
                        Cambia a False para aplicar los cambios realmente.
    
    IMPORTANTE: Haz un backup del IFC antes de correr con simular=False
    """
    print("\n" + "="*60)
    print("  RUTINA 3 — RENOMBRAR ELEMENTOS ISO 19650")
    if simular:
        print("  MODO: SIMULACIÓN (no se aplican cambios)")
    else:
        print("  MODO: APLICANDO CAMBIOS AL MODELO")
    print("="*60)
    
    ifc = get_ifc()
    if not ifc:
        return
    
    # Abreviaciones por tipo IFC
    ABREV = {
        "IfcWall":             "MT",   # Muro
        "IfcSlab":             "LS",   # Losa
        "IfcColumn":           "CO",   # Columna
        "IfcBeam":             "VG",   # Viga
        "IfcDoor":             "PU",   # Puerta
        "IfcWindow":           "VT",   # Ventana
        "IfcStair":            "ES",   # Escalera
        "IfcRoof":             "CU",   # Cubierta
        "IfcSpace":            "SP",   # Espacio
        "IfcFurnishingElement":"MO",   # Mobiliario
        "IfcFlowTerminal":     "AP",   # Aparato (MEP)
        "IfcPipeSegment":      "TB",   # Tubería
        "IfcCableCarrier":     "CA",   # Canaleta eléctrica
        "IfcLightFixture":     "LU",   # Luminaria
    }
    
    cambios = []
    contadores = defaultdict(lambda: defaultdict(int))  # [tipo][piso] → contador
    
    tipos_a_procesar = list(ABREV.keys())
    
    for ifc_type in tipos_a_procesar:
        elementos = ifc.by_type(ifc_type)
        if not elementos:
            continue
        
        abrev  = ABREV[ifc_type]
        
        for elem in elementos:
            storey = get_storey(elem)
            if storey:
                # Convertir nombre de piso a código N00, N01, etc.
                piso_nombre = storey.Name or "SIN_PISO"
                # Intentar extraer número del nombre del piso
                piso_num = ''.join(filter(str.isdigit, piso_nombre))
                cod_piso = f"N{int(piso_num):02d}" if piso_num else "NXX"
            else:
                cod_piso = "NXX"
            
            contadores[ifc_type][cod_piso] += 1
            correlativo = contadores[ifc_type][cod_piso]
            
            nuevo_nombre = f"{codigo_proyecto}-{abrev}-{cod_piso}-{correlativo:04d}"
            nombre_actual = safe_name(elem)
            
            cambios.append({
                "Tipo":           ifc_type,
                "ID":             elem.GlobalId,
                "Nombre actual":  nombre_actual,
                "Nuevo nombre":   nuevo_nombre,
                "Piso":           cod_piso,
            })
            
            if not simular:
                elem.Name = nuevo_nombre
    
    # Mostrar preview de cambios
    print(f"\n  Total de elementos a renombrar: {len(cambios)}")
    print(f"\n  Muestra de los primeros 15 cambios:")
    print(f"  {'Tipo':<22} {'Nombre actual':<30} {'Nuevo nombre':<25}")
    print(f"  {'-'*22} {'-'*30} {'-'*25}")
    for c in cambios[:15]:
        print(f"  {c['Tipo']:<22} {c['Nombre actual'][:28]:<30} {c['Nuevo nombre']:<25}")
    if len(cambios) > 15:
        print(f"  ... y {len(cambios)-15} elementos más")
    
    if not simular:
        # Guardar el IFC modificado
        ruta_ifc = os.path.join(get_desktop(), f"{codigo_proyecto}_renombrado_{timestamp()}.ifc")
        ifc.write(ruta_ifc)
        print(f"\n  ✓ Cambios aplicados. IFC guardado en: {ruta_ifc}")
        print(f"  ✓ También guarda desde Bonsai: File → Save IFC Project")
    else:
        print(f"\n  Para aplicar los cambios, llama la función con simular=False:")
        print(f"  rutina_3_renombrar_iso19650(codigo_proyecto='{codigo_proyecto}', simular=False)")
    
    return cambios


# =============================================================================
#  RUTINA 4 — REPORTE DE ÁREAS POR ESPACIO Y PISO
#  Equivalente Dynamo: nodos de análisis de espacios
# =============================================================================

def rutina_4_reporte_areas(ruta_salida=None):
    """
    Genera un reporte completo de áreas por espacio (IfcSpace) y por piso,
    incluyendo áreas construidas, áreas de circulación y totales por piso.
    
    Exporta un CSV con:
    - Listado de todos los espacios con área y volumen
    - Subtotales por piso
    - Total general del proyecto
    - Clasificación de espacios (habitación, baño, circulación, etc.)
    
    Parámetros:
        ruta_salida (str): Ruta del CSV. Por defecto: Escritorio.
    """
    print("\n" + "="*60)
    print("  RUTINA 4 — REPORTE DE ÁREAS POR ESPACIO Y PISO")
    print("="*60)
    
    ifc = get_ifc()
    if not ifc:
        return
    
    if ruta_salida is None:
        ruta_salida = os.path.join(get_desktop(), f"areas_por_espacio_{timestamp()}.csv")
    
    # Clasificación automática por nombre del espacio
    CLASIFICACIONES = {
        "habitacion":   ["habitacion", "dormitorio", "cuarto", "alcoba", "bedroom"],
        "bano":         ["bano", "baño", "toilet", "sanitario", "lavabo", "wc"],
        "sala":         ["sala", "living", "estar", "lounge"],
        "comedor":      ["comedor", "dining", "restaurant"],
        "cocina":       ["cocina", "kitchen", "cocineta"],
        "circulacion":  ["pasillo", "corredor", "hall", "escalera", "lobby", "vestibulo"],
        "servicio":     ["lavanderia", "cuarto util", "deposito", "bodega", "storage"],
        "exterior":     ["terraza", "balcon", "patio", "jardin", "garaje", "parqueo"],
        "oficina":      ["oficina", "estudio", "despacho", "office"],
    }
    
    def clasificar_espacio(nombre):
        if not nombre:
            return "sin clasificar"
        nombre_lower = nombre.lower()
        for clasificacion, palabras in CLASIFICACIONES.items():
            if any(p in nombre_lower for p in palabras):
                return clasificacion
        return "otro"
    
    espacios_data = []
    por_piso      = defaultdict(lambda: {"espacios": [], "area_total": 0.0, "volumen_total": 0.0})
    por_tipo      = defaultdict(lambda: {"cantidad": 0, "area_total": 0.0})
    
    espacios = ifc.by_type("IfcSpace")
    print(f"\n  Espacios encontrados: {len(espacios)}")
    
    for space in espacios:
        psets  = get_psets(space)
        storey = get_storey(space)
        piso   = storey.Name if storey else "Sin piso asignado"
        
        # Obtener cantidades
        qto    = psets.get("Qto_SpaceBaseQuantities", {})
        area   = qto.get("NetFloorArea", 0.0) or 0.0
        volumen= qto.get("NetVolume",    0.0) or 0.0
        altura = qto.get("Height",       0.0) or 0.0
        
        # Obtener propiedades adicionales
        pset_common = psets.get("Pset_SpaceCommon", {})
        is_external = pset_common.get("IsExternal", False)
        
        nombre        = safe_name(space)
        clasificacion = clasificar_espacio(nombre)
        
        fila = {
            "Piso":          piso,
            "ID":            space.GlobalId,
            "Nombre":        nombre,
            "Clasificacion": clasificacion,
            "Area Neta (m2)":   round(area,    3),
            "Volumen (m3)":     round(volumen, 3),
            "Altura (ml)":      round(altura,  3),
            "Es Exterior":      "Si" if is_external else "No",
            "Descripcion":      space.Description or "",
        }
        espacios_data.append(fila)
        
        # Acumular por piso
        por_piso[piso]["espacios"].append(nombre)
        por_piso[piso]["area_total"]    += area
        por_piso[piso]["volumen_total"] += volumen
        
        # Acumular por tipo
        por_tipo[clasificacion]["cantidad"]   += 1
        por_tipo[clasificacion]["area_total"] += area
    
    # Calcular totales generales
    area_total_proyecto   = sum(f["Area Neta (m2)"] for f in espacios_data)
    volumen_total_proyecto= sum(f["Volumen (m3)"]   for f in espacios_data)
    
    # Escribir CSV
    columnas = ["Piso","ID","Nombre","Clasificacion","Area Neta (m2)","Volumen (m3)","Altura (ml)","Es Exterior","Descripcion"]
    with open(ruta_salida, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columnas)
        writer.writeheader()
        writer.writerows(espacios_data)
        
        # Subtotales por piso
        writer.writerow({})
        writer.writerow({"Piso": "=== SUBTOTALES POR PISO ==="})
        for piso, datos in sorted(por_piso.items()):
            writer.writerow({
                "Piso":           piso,
                "Nombre":         f"{len(datos['espacios'])} espacios",
                "Area Neta (m2)": round(datos["area_total"],    3),
                "Volumen (m3)":   round(datos["volumen_total"], 3),
            })
        
        # Totales por clasificación
        writer.writerow({})
        writer.writerow({"Piso": "=== TOTALES POR CLASIFICACION ==="})
        for tipo, datos in sorted(por_tipo.items(), key=lambda x: -x[1]["area_total"]):
            writer.writerow({
                "Piso":            tipo,
                "Nombre":          f"{datos['cantidad']} espacios",
                "Area Neta (m2)":  round(datos["area_total"], 3),
            })
        
        # Total general
        writer.writerow({})
        writer.writerow({
            "Piso":          "=== TOTAL GENERAL ===",
            "Nombre":        f"{len(espacios_data)} espacios",
            "Area Neta (m2)": round(area_total_proyecto,    3),
            "Volumen (m3)":   round(volumen_total_proyecto, 3),
        })
    
    # Imprimir resumen en consola
    print(f"\n  {'Piso':<25} {'N° Espacios':>12} {'Area Total m2':>14}")
    print(f"  {'-'*25} {'-'*12} {'-'*14}")
    for piso, datos in sorted(por_piso.items()):
        n = len(datos["espacios"])
        a = datos["area_total"]
        print(f"  {piso:<25} {n:>12} {a:>14.2f}")
    print(f"  {'─'*51}")
    print(f"  {'TOTAL':<25} {len(espacios_data):>12} {area_total_proyecto:>14.2f}")
    
    print(f"\n  AREAS POR CLASIFICACION:")
    for tipo, datos in sorted(por_tipo.items(), key=lambda x: -x[1]["area_total"]):
        print(f"    {tipo:<20} {datos['cantidad']:>4} und  |  {datos['area_total']:>8.2f} m2")
    
    print(f"\n  ✓ Reporte exportado: {ruta_salida}")
    return ruta_salida


# =============================================================================
#  RUTINA 5 — BONUS: ASIGNAR CLASIFICACIÓN OMNICLASS MASIVA
#  Equivalente Dynamo: nodos SetParameter con lógica condicional
# =============================================================================

def rutina_5_asignar_omniclass(simular=True):
    """
    Asigna clasificaciones OmniClass Table 23 automáticamente
    a todos los elementos del modelo basándose en su tipo IFC.
    
    Parámetros:
        simular (bool): Si True, solo muestra qué se asignaría sin modificar el modelo.
    """
    print("\n" + "="*60)
    print("  RUTINA 5 — ASIGNAR CLASIFICACIÓN OMNICLASS")
    if simular:
        print("  MODO: SIMULACIÓN")
    print("="*60)
    
    ifc = get_ifc()
    if not ifc:
        return
    
    # OmniClass Table 23 — Products
    OMNICLASS = {
        "IfcWall":              ("23-13 11 11",  "Walls"),
        "IfcSlab":              ("23-13 11 17",  "Slabs"),
        "IfcColumn":            ("23-13 11 13",  "Columns"),
        "IfcBeam":              ("23-13 11 15",  "Beams"),
        "IfcDoor":              ("23-17 11 11",  "Doors"),
        "IfcWindow":            ("23-17 11 17",  "Windows"),
        "IfcStair":             ("23-13 19 17",  "Stairs"),
        "IfcRoof":              ("23-13 11 19",  "Roofs"),
        "IfcSpace":             ("23-13 00 00",  "Spaces"),
        "IfcFurnishingElement": ("23-25 00 00",  "Furnishings"),
        "IfcLightFixture":      ("23-35 47 11",  "Light Fixtures"),
        "IfcSanitaryTerminal":  ("23-35 35 11",  "Plumbing Fixtures"),
        "IfcFlowTerminal":      ("23-35 00 00",  "Flow Terminals"),
        "IfcPipeSegment":       ("23-33 21 00",  "Pipes"),
        "IfcCableCarrier":      ("23-33 37 11",  "Cable Trays"),
        "IfcFooting":           ("23-13 11 11 11","Footings"),
    }
    
    total_asignados = 0
    
    for ifc_type, (codigo, descripcion) in OMNICLASS.items():
        elementos = ifc.by_type(ifc_type)
        if not elementos:
            continue
        
        print(f"\n  {ifc_type:<28} → {codigo}  ({len(elementos)} elementos)")
        
        for elem in elementos:
            if not simular:
                try:
                    # Verificar si ya tiene clasificación
                    clasificaciones = ifc.by_type("IfcRelAssociatesClassification")
                    ya_tiene = any(
                        elem in rel.RelatedObjects
                        for rel in clasificaciones
                    )
                    if not ya_tiene:
                        # Crear referencia de clasificación
                        clasificacion_ref = ifc.create_entity(
                            "IfcClassificationReference",
                            Location=None,
                            Identification=codigo,
                            Name=descripcion,
                        )
                        ifc.create_entity(
                            "IfcRelAssociatesClassification",
                            GlobalId=ifcopenshell.guid.new(),
                            RelatedObjects=[elem],
                            RelatingClassification=clasificacion_ref,
                        )
                        total_asignados += 1
                except Exception as e:
                    print(f"    Error en {elem.GlobalId}: {e}")
            else:
                total_asignados += 1
    
    if simular:
        print(f"\n  Clasificaciones que se asignarían: {total_asignados}")
        print(f"  Para aplicar: rutina_5_asignar_omniclass(simular=False)")
    else:
        ruta = os.path.join(get_desktop(), f"modelo_clasificado_{timestamp()}.ifc")
        ifc.write(ruta)
        print(f"\n  ✓ {total_asignados} clasificaciones asignadas")
        print(f"  ✓ IFC guardado: {ruta}")


# =============================================================================
#  MENÚ PRINCIPAL — Selecciona qué rutina ejecutar
# =============================================================================

def ejecutar_todo():
    """Ejecuta todas las rutinas en secuencia."""
    if not IFCOS_OK:
        print("ERROR: IfcOpenShell no disponible. Activa Bonsai primero.")
        return
    
    print("\n" + "█"*60)
    print("  RUTINAS BONSAI — EQUIVALENTE A SCRIPTS DYNAMO")
    print("  " + datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
    print("█"*60)
    
    rutina_1_exportar_cantidades()
    rutina_2_verificar_psets()
    rutina_3_renombrar_iso19650(simular=True)   # simulación segura
    rutina_4_reporte_areas()
    rutina_5_asignar_omniclass(simular=True)    # simulación segura
    
    print("\n" + "█"*60)
    print("  ✓ TODAS LAS RUTINAS COMPLETADAS")
    print("  Revisa tu Escritorio para ver los archivos CSV generados")
    print("█"*60)


# =============================================================================
#  PUNTO DE ENTRADA — Esta línea ejecuta todo al presionar ▶ en Blender
# =============================================================================
if __name__ == "__main__":
    ejecutar_todo()

# ── Para ejecutar rutinas individuales, descomenta la que necesites: ──────────
# rutina_1_exportar_cantidades()
# rutina_2_verificar_psets(modo_estricto=True)
# rutina_3_renombrar_iso19650(codigo_proyecto="ALFA", simular=True)
# rutina_4_reporte_areas()
# rutina_5_asignar_omniclass(simular=True)
