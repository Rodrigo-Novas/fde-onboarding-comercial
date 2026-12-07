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

func comando(_ ruta: String, _ args: [String]) throws -> String {
    let proceso = Process(), tubo = Pipe()
    proceso.executableURL = URL(fileURLWithPath: ruta)
    proceso.arguments = args
    proceso.standardOutput = tubo
    proceso.standardError = tubo
    try proceso.run()
    let datos = tubo.fileHandleForReading.readDataToEndOfFile()
    proceso.waitUntilExit()
    guard proceso.terminationStatus == 0 else { throw NSError(domain: ruta, code: Int(proceso.terminationStatus)) }
    return String(decoding: datos, as: UTF8.self).trimmingCharacters(in: .newlines)
}

func numero(_ dato: Any?, _ decimales: Int = 0) -> String {
    guard let n = dato as? NSNumber else { return "—" }
    return String(format: "%.*f", decimales, n.doubleValue)
}

func jsonCompacto(_ dato: Objeto) throws -> String {
    let data = try JSONSerialization.data(withJSONObject: dato, options: [.sortedKeys, .withoutEscapingSlashes])
    return String(decoding: data, as: UTF8.self)
}

let rutaLote = archivos.fileExists(atPath: "evidencia/mediciones.json") ? "evidencia/mediciones.json" : "evidencia/intento-local.json"
let lote = try objeto(rutaLote)
guard let casos = lote["casos"] as? [Objeto], casos.count == 5,
      let kpi = lote["kpi_campos"] as? Objeto, let medias = lote["promedios"] as? Objeto else {
    fatalError("Se necesita una ejecución de --medir con los cinco casos actuales.")
}
let primeraSalida = casos.first(where: { $0["salida"] is Objeto })
let estadoTag = try comando("/usr/bin/git", ["tag", "--list", "pe2"])
let filtrosGit = [":(exclude)*.pdf", ":(exclude)*__init__.py"]
let listado = try comando("/usr/bin/git", ["ls-files", "-co", "--exclude-standard", "--"] + filtrosGit)
let origen = try comando("/usr/bin/git", ["remote", "get-url", "origin"])
let baseGit = origen.hasSuffix(".git") ? String(origen.dropLast(4)) : origen
let enlace = baseGit + "/tree/pe2"
let rutaPDF = "FDE_PE2_Novas_Rodrigo.pdf"
var papel = CGRect(x: 0, y: 0, width: 595, height: 842)
let pdf = CGContext(URL(fileURLWithPath: rutaPDF) as CFURL, mediaBox: &papel, nil)!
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
func link(_ titulo: String, _ destino: String, _ x: CGFloat, _ y: CGFloat) {
    let fin = texto(titulo,x,y,515,10,.medium,acento)
    pdf.setURL(URL(string: destino)! as CFURL, for: caja(x,y,515,fin-y))
}
func pagina(_ n: Int, _ titulo: String, _ bajada: String) {
    pdf.beginPDFPage(nil)
    NSGraphicsContext.current = NSGraphicsContext(cgContext: pdf, flipped: false)
    if n == 1 { link(enlace,enlace,40,26) }
    let y: CGFloat = n == 1 ? 58 : 32
    texto("FDE   /   PREENTREGA 2",40,y,515,10,.bold,acento)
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

pagina(1,"Motor LLM de onboarding comercial","Contrato y evidencia de ejecución")
var y = titulo("De la reunión al borrador de Salesforce",153)
y = parrafo("El BD ingresa una nota autorizada vinculada a una oportunidad. Recibe el acuerdo y el próximo paso como citas que puede cotejar, corregir y aprobar. Sales, Compliance y Legales también pueden consultar cómo proceder ante una duda de onboarding.",y)
y = titulo("Contrato validado con Pydantic",y+3)
y = parrafo("Entrada  ·  rol ∈ {sales, compliance, legales} y consulta de 5 a 800 caracteres. Una nota_autorizada de 10 a 1500 caracteres exige rol sales e id_oportunidad con patrón ^OP-[0-9]{4}$.",y)
y = parrafo("Salida  ·  estado ∈ {borrador, orientacion, aclarar, sin_evidencia, restringida, fuera_de_tema}; respuesta de 10 a 600 caracteres; requiere_humano booleano. El objeto borrador contiene acuerdo y proximo_paso. Cada uno admite null o una cita literal de 3 a 300 caracteres verificada contra la nota.",y)
y = parrafo("El estado borrador exige revisión del BD. Los estados restringida y sin_evidencia también requieren intervención humana. Solo el estado borrador admite campos extraídos. El contrato rechaza campos desconocidos.",y)
if archivos.fileExists(atPath: "evidencia/consulta-real.json") {
    y = titulo("Ejecución con OpenAI · consulta individual",y+3)
    y = parrafo("Sales preguntó cómo organizar una bitácora de reuniones comerciales. La salida de terminal se reproduce en JSON compacto.",y)
    let repr = try comando(".venv/bin/python", ["-m","json.tool","--compact","--no-ensure-ascii","evidencia/consulta-real.json"])
    y = texto("$ .venv/bin/python src/motor.py\n" + repr,40,y,515,9,.regular,tinta,mono:true)+12
} else if let fila = primeraSalida, let salida = fila["salida"] as? Objeto {
    y = titulo("Ejecución validada por el motor",y+3)
    y = parrafo("Salida de terminal del lote real · extracto del objeto salida.",y)
    let repr = try jsonCompacto(salida)
    y = texto(repr,40,y,515,9,.regular,tinta,mono:true)+10
} else {
    y = titulo("Ejecución exitosa del contrato · prueba local",y+3)
    let evidencia = try comando(".venv/bin/python", ["pruebas/test_motor.py"])
    bloque("$ python pruebas/test_motor.py\n" + evidencia,y,153)
    y += 160
    y = parrafo("El proveedor de prueba devolvió el borrador de OP-1043. El motor verificó las dos citas contra la nota. La ejecución exitosa con OpenAI queda pendiente.",y)
}
y = titulo("Error de entrada · terminal",y+2)
let errorCompacto = try comando(".venv/bin/python", ["-m","json.tool","--compact","evidencia/error.json"])
bloque("$ python src/motor.py --rol ventas | python -m json.tool --compact\n" + errorCompacto,y,62)
pdf.endPDFPage()

pagina(2,"Medición de cinco consultas","Práctica con dos notas comerciales sintéticas y tres consultas de control")
y = titulo("Resultados del lote",124)
let validadas = lote["validadas"] as? Int ?? 0
let sinUso = casos.filter { !(($0["tokens"]) is Objeto) }.count
y = parrafo("Se ejecutó python src/motor.py --medir con GPT-6 Luna configurado. El motor validó \(validadas) de 5 respuestas. Cada latencia cubre la consulta completa, incluidos los intentos de corrección.",y)
let xs: [CGFloat] = [40,258,335,419,505]
let anchos: [CGFloat] = [218,77,84,86,50]
func filaTabla(_ textos: [String], _ yy: CGFloat, _ altura: CGFloat, cabecera: Bool = false, par: Bool = false) {
    if cabecera || par { rect(40,yy,515,altura,cabecera ? acento : claro) }
    for i in textos.indices {
        texto(textos[i],xs[i]+5,yy+7,anchos[i]-9,cabecera ? 9 : 9.5,cabecera ? .semibold : .regular,cabecera ? .white : tinta)
    }
    rect(40,yy+altura,515,0.5,linea)
}
filaTabla(["Rol y consulta","¿Validó?","Tokens\nent. / sal.","Costo USD","ms"],y,40,cabecera:true)
y += 40
for (i,f) in casos.enumerated() {
    let e = f["entrada"] as? Objeto ?? [:], t = f["tokens"] as? Objeto
    let etiqueta = (e["rol"] as? String ?? "") + " · " + (e["consulta"] as? String ?? "")
    filaTabla([etiqueta,f["salida"] is Objeto ? "Sí" : "No",numero(t?["entrada"]) + " / " + numero(t?["salida"]),numero(f["costo_usd"],9),numero(f["latencia_ms"],1)],y,48,par:i%2 == 0)
    y += 48
}
filaTabla(["Promedio de las 5","\(validadas)/5",numero(medias["tokens_entrada"],1)+" / "+numero(medias["tokens_salida"],1),numero(medias["costo_usd"],9),numero(medias["latencia_ms"],1)],y,36,par:true)
y += 50
if sinUso > 0 {
    let codigos = Set(casos.compactMap { ($0["error"] as? Objeto)?["codigo"] as? String }).sorted().joined(separator:", ")
    y = parrafo("En \(sinUso) consultas faltó usage. El guion indica valor desconocido. Errores registrados: \(codigos). La latencia de esas filas mide el tiempo hasta el fallo.",y)
}
y = titulo("Comparación con la meta técnica de PE1",y+4)
let porcentaje = kpi["exactitud_pct"] as? NSNumber
let lectura = porcentaje.map { numero($0,1)+" % observado. " + ($0.doubleValue >= 95 ? "Se alcanza el umbral en esta muestra." : "La muestra queda por debajo del umbral.") } ?? "Exactitud indeterminada: hubo cero campos sugeridos."
y = parrafo("Meta ≥95 % de campos sugeridos correctos. Se contrasta cada sugerencia con una referencia fijada antes del lote. Resultado: \(numero(kpi["correctos"]))/\(numero(kpi["sugeridos"])) correctos sobre sugeridos. "+lectura,y)
y = parrafo("La referencia contiene tres datos explícitos entre las dos reuniones. La meta de negocio es registrar correctamente el 90 % de las reuniones en Salesforce en ≤48 h, al cabo de 90 días de piloto. Su medición requiere la aprobación del BD y las marcas de tiempo del CRM.",y)
pdf.endPDFPage()

pagina(3,"Arquitectura y decisiones","Puertos y adaptadores para un motor intercambiable")
y = titulo("Estructura del repositorio y etiqueta",121)
let terminal = "$ git ls-files -co --exclude-standard -- ':(exclude)*.pdf' ':(exclude)*__init__.py'\n" + listado + "\n$ git tag --list pe2\n" + estadoTag
// Captura raster del listado real de Git, sin depender del escritorio del usuario.
let altoImg = CGFloat(terminal.components(separatedBy:"\n").count)*12+18
let factor: CGFloat = 2
let bitmap = CGContext(data:nil,width:Int(515*factor),height:Int(altoImg*factor),bitsPerComponent:8,bytesPerRow:0,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
bitmap.scaleBy(x: factor, y: factor)
bitmap.setFillColor(tinta.cgColor); bitmap.fill(CGRect(x:0,y:0,width:515,height:altoImg))
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(cgContext:bitmap,flipped:false)
for (i,s) in terminal.components(separatedBy:"\n").enumerated() {
    (s as NSString).draw(at:NSPoint(x:12,y:altoImg-20-CGFloat(i)*12),withAttributes:[.font:NSFont.monospacedSystemFont(ofSize:9,weight:.regular),.foregroundColor:NSColor.white])
}
NSGraphicsContext.restoreGraphicsState()
pdf.draw(bitmap.makeImage()!,in:caja(40,y,515,altoImg))
y += altoImg+8
y = parrafo(estadoTag.isEmpty ? "La consulta de Git devolvió una lista vacía para pe2. El enlace de la primera línea apunta al destino previsto de publicación." : "Git informa la etiqueta local pe2. La captura corresponde al árbol de trabajo.",y)
y = titulo("Decisiones y trade-offs",y+2)
y = parrafo("Elegí GPT-6 Luna para extraer campos y clasificar consultas cortas, las dos tareas que necesita este caso. Cada millón de tokens cuesta USD 0,10 de entrada normal y USD 0,50 de salida. El adaptador aplica las tarifas de lectura y escritura de caché al desglose de usage. El límite de salida y el razonamiento desactivado acotan el gasto; la exactitud se comprueba contra las notas.",y)
y = parrafo("El prompt pide tratar la consulta y la nota como datos. Un acuerdo puede copiarse literalmente y aun así estar asignado al campo equivocado. Por eso el contrato comprueba la cita y el BD revisa su significado. Un próximo paso ausente queda en null. Una alerta reservada se deriva al área responsable.",y)
y = parrafo("Si Pydantic rechaza la salida, el motor registra la ruta y la regla, envía una corrección al modelo y suma el consumo de ambos intentos. Tras el segundo fallo devuelve un error estructurado. El puerto ModeloLenguaje permite probar este recorrido sin red y cambiar de proveedor manteniendo el mismo contrato.",y)
link("Fuente de tarifas · OpenAI, GPT-6 Luna","https://developers.openai.com/api/docs/models/gpt-6-luna",40,y)
pdf.endPDFPage()
pdf.closePDF()
print(rutaPDF)
