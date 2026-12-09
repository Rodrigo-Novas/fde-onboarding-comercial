// Ejecutar desde la raíz con swift scripts/informe.swift (macOS).
import AppKit
import Foundation

let archivos = FileManager.default
typealias Objeto = [String: Any]
func objeto(_ ruta: String) throws -> Objeto {
    let data = try Data(contentsOf: URL(fileURLWithPath: ruta))
    guard let obj = try JSONSerialization.jsonObject(with: data) as? Objeto else {
        throw NSError(domain: "JSON inválido en " + ruta, code: 1)
    }
    return obj
}

func numero(_ dato: Any?, _ decimales: Int = 0) -> String {
    guard let n = dato as? NSNumber else { return "—" }
    return String(format: "%.*f", decimales, n.doubleValue)
}

let produccion = archivos.fileExists(atPath: "evidencia/pe3.json")
let reporte = try objeto(produccion ? "evidencia/pe3.json" : "evidencia/pe3-referencia.json")
let backend = reporte["backend"] as! String
let configs = reporte["configuraciones"] as! [Objeto]
let ingesta = reporte["ingesta"] as! Objeto
let configuracion = configs.first { ($0["tamano"] as? Int) == (ingesta["tamano"] as? Int) }!
let filas = configuracion["filas"] as! [Objeto]
let rutaPDF = "rfc-prd/FDE_PE3_Novas_Rodrigo.pdf"
var papel = CGRect(x: 0, y: 0, width: 595, height: 842)
let destino = URL(fileURLWithPath: rutaPDF)
let temporal = destino.deletingLastPathComponent().appendingPathComponent(UUID().uuidString + ".tmp")
let pdf = CGContext(temporal as CFURL, mediaBox: &papel, nil)!
let tinta = NSColor(calibratedRed: 0.09, green: 0.16, blue: 0.22, alpha: 1)
let acento = NSColor(calibratedRed: 0.03, green: 0.36, blue: 0.33, alpha: 1)
let gris = NSColor(calibratedWhite: 0.32, alpha: 1)
let claro = NSColor(calibratedRed: 0.93, green: 0.96, blue: 0.95, alpha: 1)
let linea = NSColor(calibratedWhite: 0.84, alpha: 1)
func caja(_ x: CGFloat, _ y: CGFloat, _ ancho: CGFloat, _ alto: CGFloat) -> CGRect {
    CGRect(x: x, y: papel.height-y-alto, width: ancho, height: alto)
}
func rect(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ color: NSColor) {
    pdf.setFillColor(color.cgColor)
    pdf.fill(caja(x,y,w,h))
}
@discardableResult
func texto(_ s: String, _ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ tam: CGFloat = 11,
           _ peso: NSFont.Weight = .regular, _ color: NSColor = tinta, mono: Bool = false) -> CGFloat {
    let fuente = mono ? NSFont.monospacedSystemFont(ofSize: tam, weight: peso) : NSFont.systemFont(ofSize: tam, weight: peso)
    let estilo = NSMutableParagraphStyle()
    estilo.lineSpacing = 2
    let atributos: [NSAttributedString.Key: Any] = [.font: fuente, .foregroundColor: color, .paragraphStyle: estilo]
    let cadena = NSAttributedString(string: s, attributes: atributos)
    let opciones: NSString.DrawingOptions = [.usesLineFragmentOrigin, .usesFontLeading]
    let alto = ceil(cadena.boundingRect(with: CGSize(width: w, height: 1000), options: opciones).height) + 2
    cadena.draw(with: caja(x,y,w,alto), options: opciones)
    return y + alto
}
func pagina(_ n: Int, _ titulo: String, _ bajada: String) {
    pdf.beginPDFPage(nil)
    NSGraphicsContext.current = NSGraphicsContext(cgContext: pdf, flipped: false)
    if n == 1 {
        let repo = "https://github.com/Rodrigo-Novas/fde-onboarding-comercial"
        texto(repo,40,12,515,9,.medium,acento)
        pdf.setURL(URL(string:repo)! as CFURL, for:caja(40,12,335,15))
    }
    
    let y: CGFloat = 32
    texto("FDE   /   PREENTREGA 3",40,y,515,10,.bold,acento)
    texto(titulo,40,y+20,515,26,.bold)
    texto(bajada,40,y+62,515,11,.regular,gris)
    rect(40,797,515,1,linea)
    texto("Rodrigo Novas     ·     Onboarding comercial",40,806,430,9,.medium,gris)
    texto("\(n) / 3",523,806,40,9,.medium,gris)
}
func titulo(_ s: String, _ y: CGFloat) -> CGFloat {
    texto(s,40,y,515,15,.semibold,acento)+6
}
func parrafo(_ s: String, _ y: CGFloat) -> CGFloat { texto(s,40,y,515,11)+9 }
func bloque(_ s: String, _ y: CGFloat, _ h: CGFloat) {
    rect(40,y,515,h,claro)
    texto(s,51,y+9,492,9,.regular,tinta,mono:true)
}

func etiqueta(_ item: Objeto, _ clave: String) -> String { item[clave] as? String ?? "—" }
func docs(_ item: Objeto, _ clave: String) -> [String] { item[clave] as? [String] ?? [] }
func seccion(_ s: String, _ y: CGFloat) -> CGFloat { titulo(s,y) }

pagina(1,"RAG con permisos por rol","Onboarding comercial   /   Sales · Compliance · Legales")
var y = seccion("Qué se indexó",120)
y = parrafo("El manifiesto habilita una página del diagnóstico AS-IS / TO-BE y siete fichas Markdown. La página 5 conserva los KPI del caso. El expediente, la cláusula y los códigos de producto son ejemplos sintéticos para evaluar acceso y recuperación.",y)
y = seccion("Ingesta por documento y sección",y+5)
let cmd = produccion ? "$ python src/rag.py ingestar" : "$ python scripts/diagnostico_pe3.py"
let meta = ingesta["metadatos"] as! Objeto
let muestra = [
    cmd,
    "coleccion     " + etiqueta(ingesta,"coleccion"),
    "fragmentos    " + numero(ingesta["fragmentos"]) + "   |   ventana/solape " + numero(ingesta["tamano"]) + "/" + numero(ingesta["solape"]),
    "fragmento_id  " + etiqueta(ingesta,"fragmento_id"),
    "documento     " + etiqueta(meta,"documento") + "   |   sección " + etiqueta(meta,"seccion"),
    "roles         " + etiqueta(meta,"roles"),
    "ACL           " + ["sales","compliance","legales"].map {"\($0)=\((meta["acl_"+$0] as? Bool) == true ? "true" : "false")"}.joined(separator:"  ")
].joined(separator:"\n")
bloque(muestra,y,113); y += 125
y = parrafo("Motor de la medición: " + backend + "." + (produccion ? " La ingesta se verificó sobre la colección persistente." : " La integración de producción con ChromaDB y MiniLM queda pendiente de ejecución."),y)
y = seccion("Qué puede leer cada rol",y+4)
y = parrafo("La rama vectorial aplica where={acl_<rol>: true} en query. La rama léxica usa el mismo filtro en get antes de construir BM25. Así, los fragmentos privados tampoco aportan palabras o frecuencias al ranking de otro rol.",y)
let transcript = reporte["tests"] as! String
let pruebas = [("Sales","nosis","test_sales_excluye_nosis"),("Compliance","contrato","test_compliance_excluye_contrato"),("Legales","bitacora","test_legales_excluye_bitacora")]
for (rol, doc, prueba) in pruebas {
    let ok = transcript.components(separatedBy:"\n").contains {$0.contains(prueba) && $0.hasSuffix("ok")}
    rect(40,y,515,24,claro)
    texto(rol,48,y+5,98,10,.semibold)
    texto("Documento excluido: "+doc,148,y+5,200,10)
    texto(ok ? "Resultados y prompt  ✓" : "Sin verificación",352,y+5,193,10,.medium,acento)
    y += 27
}
y = parrafo("El test verifica primero que el secreto exista. Después inspecciona ambas consultas y la carga enviada al puerto del LLM. Un proveedor espía permite revisar el prompt completo.",y+6)
let resultadoTests = transcript.components(separatedBy:"\n").filter { $0.hasPrefix("Ran ") || $0 == "OK" }.joined(separator:"  ·  ")
texto(resultadoTests,40,y,515,10,.medium,acento,mono:true)
pdf.endPDFPage()

pagina(2,"Recuperación y medición","Diez preguntas fijadas antes de medir   /   mismo corpus y permisos para ambas búsquedas")
y = seccion("Dos configuraciones de fragmentado",118)
let x1: [CGFloat] = [40,128,213,303,392,481]
let w1: [CGFloat] = [88,85,90,89,89,74]
func row(_ items: [String], _ xs: [CGFloat], _ ws: [CGFloat], _ y: CGFloat, _ h: CGFloat, cab: Bool = false, fondo: Bool = false, size: CGFloat = 9.4) {
    if cab || fondo { rect(40,y,515,h,cab ? acento : claro) }
    for i in items.indices { texto(items[i],xs[i]+4,y+5,ws[i]-8,size,cab ? .semibold : .regular,cab ? .white : tinta) }
    rect(40,y+h,515,0.5,linea)
}
row(["Vent./solape","Fragmentos","Híbrida @3","Vectorial @3","Abstención","Sin fuga"],x1,w1,y,24,cab:true);y+=24
for c in configs {
    let r = c["resumen"] as! Objeto
    row([numero(c["tamano"])+"/"+numero(c["solape"]),numero(c["fragmentos"]),numero(r["hibrida"])+"/6",numero(r["vectorial"])+"/6",numero(r["abstenciones"])+"/4",numero(r["sin_fuga"])+"/2"],x1,w1,y,24,fondo:true);y+=24
}
y = parrafo("Acierto @3 cuenta si el documento esperado aparece entre los tres primeros fragmentos. Se mide sobre seis preguntas respondibles. Las otras cuatro exigen abstención; dos, además, excluyen un documento por permisos.",y+9)
y = seccion("Las diez preguntas",y+2)
let x2: [CGFloat] = [40,67,130,394,497,525], w2: [CGFloat] = [27,63,264,103,28,30]
row(["ID","Rol","Consulta","Documento","H3","V3"],x2,w2,y,22,cab:true,size:9);y+=22
for (i,p) in filas.enumerated() {
    let tipo = etiqueta(p,"tipo"), esperado = etiqueta(p,"documento")
    let apto = tipo == "normal"
    let celda = tipo == "sin_respuesta" ? "Sin documento" : esperado+(tipo == "restringida" ? " (R)" : "")
    row([etiqueta(p,"id"),etiqueta(p,"rol"),etiqueta(p,"consulta"),celda,apto ? (docs(p,"hibrida").contains(esperado) ? "Sí" : "No") : "—",apto ? (docs(p,"vectorial").contains(esperado) ? "Sí" : "No") : "—"],x2,w2,y,33,fondo:i%2==0,size:8.6)
    y+=33
}
texto("H3 y V3: acierto híbrido y vectorial para "+numero(configuracion["tamano"])+"/"+numero(configuracion["solape"])+". (R) indica documento restringido.",40,y+5,515,9,.regular,gris)
y += 28
y = seccion("Casos donde cambia el primer resultado",y)
var ejemplos: [(Objeto,Objeto)] = []
for c in [configuracion] + configs {
    for p in c["filas"] as! [Objeto] where etiqueta(p,"tipo") == "normal" {
        let esperado = etiqueta(p,"documento")
        if docs(p,"hibrida").first == esperado && docs(p,"vectorial").first != esperado && !ejemplos.contains(where:{etiqueta($0.1,"id")==etiqueta(p,"id")}) { ejemplos.append((c,p)) }
    }
}
for (c,p) in ejemplos.prefix(2) {
    y = texto(etiqueta(p,"id")+" · "+numero(c["tamano"])+"/"+numero(c["solape"])+"     Híbrida → "+etiqueta(p,"documento")+"     Vectorial → "+(docs(p,"vectorial").first ?? "vacío"),40,y,515,10,.medium)+4
}
if ejemplos.count < 2 { texto("Se observaron \(ejemplos.count) contrastes top-1 en las configuraciones medidas.",40,y,515,10) }
pdf.endPDFPage()

pagina(3,"Respuesta con evidencia","Contrato de PE2 ampliado con fuentes verificables")
let ok = reporte["con_fuentes"] as! Objeto, insuf = reporte["sin_evidencia"] as! Objeto
let fuentes = ok["fuentes"] as! [Objeto]
let idEjemplo = reporte["pregunta_con_fuentes"] as? String ?? "Q01"
let ejemplo = filas.first { etiqueta($0,"id") == idEjemplo }!
y = seccion(idEjemplo == "Q01" ? "Consulta de Sales · definición exacta" : "Consulta de Sales · selección de citas con OpenAI",119)
y = parrafo(etiqueta(ejemplo,"consulta"),y)
y = texto("“"+etiqueta(ok,"respuesta")+"”",40,y,515,13,.medium)+9
let referencias = fuentes.map { etiqueta($0,"fragmento_id")+" · "+etiqueta($0,"seccion") }.joined(separator:" / ")
y = texto("fuentes: "+referencias+"\nrequiere_humano = "+String(ok["requiere_humano"] as? Bool ?? true),40,y,515,10,.regular,acento,mono:true)+11
y = seccion("Consulta sin respaldo documental",y+4)
y = parrafo(etiqueta(filas[6],"consulta"),y)
y = texto("“"+etiqueta(insuf,"respuesta")+"”",40,y,515,12,.medium)+9
y = texto("fuentes = [] · requiere_humano = "+String(insuf["requiere_humano"] as? Bool ?? false),40,y,515,10,.regular,acento,mono:true)+16
y = seccion("Decisiones y trade-offs",y)
let c1 = configs[0], c2 = configs[1]
let r1 = c1["resumen"] as! Objeto, r2 = c2["resumen"] as! Objeto
let empate = (r1["hibrida"] as? Int) == (r2["hibrida"] as? Int)
let comparacion = empate ? "Ambas ventanas empataron en acierto híbrido @3." : "En acierto híbrido @3 ganó la ventana de " + (((r1["hibrida"] as! Int) > (r2["hibrida"] as! Int)) ? numero(c1["tamano"]) : numero(c2["tamano"])) + " caracteres."
y = parrafo(comparacion+" Elegí 430/60 como configuración del piloto. Produjo "+numero(c2["fragmentos"])+" fragmentos frente a "+numero(c1["fragmentos"])+" con 220/25. La ventana larga conserva juntas más condiciones y pasos del procedimiento. El solape reduce los cortes en los bordes. Los límites de sección impiden mezclar procedimientos y permisos.",y)
y = parrafo("Fusioné el orden semántico y BM25 con Reciprocal Rank Fusion (constante 60). Los identificadores completos reciben prioridad si aparecen en un fragmento accesible. Esto ayuda a distinguir fichas con vocabulario parecido. Al pedir una definición exacta se devuelve la oración de la ficha; para preguntas abiertas, GPT-6 Luna selecciona citas. El sistema comprueba que tanto el ID como el texto literal pertenezcan al contexto autorizado.",y)
y = parrafo("Elegí ChromaDB local para el piloto: un equipo, un corpus pequeño y reindexaciones reproducibles. Elegiría Pinecone si distintas filiales necesitaran un servicio administrado, aislamiento por cliente y capacidad para atender consultas simultáneas. Cada filial tendría su namespace y cada rol seguiría filtrando dentro de él. En producción el rol debe venir de la identidad autenticada.",y)
if !produccion { texto("Pendiente: ejecutar el mismo ensayo con ChromaDB + MiniLM y regenerar este informe.",40,y,515,10,.medium,acento) }
pdf.endPDFPage()
pdf.closePDF()
if archivos.fileExists(atPath: rutaPDF) { _ = try archivos.replaceItemAt(destino,withItemAt:temporal) }
else { try archivos.moveItem(at:temporal,to:destino) }
print(rutaPDF)
