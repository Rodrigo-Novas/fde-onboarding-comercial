// Ejecutar swift scripts/informe_pe4.swift desde la raíz del proyecto en macOS.
import AppKit
import Foundation

typealias Objeto = [String:Any]
let datos = try Data(contentsOf:URL(fileURLWithPath:"evidencia/pe4.json"))
let informe = try JSONSerialization.jsonObject(with:datos) as! Objeto
let casos = informe["casos"] as! [Objeto]
let aprobado = casos.first { $0["decision"] as? String == "aprobar" }!
let rechazado = casos.first { $0["decision"] as? String == "rechazar" }!
let repo = "https://github.com/Rodrigo-Novas/fde-onboarding-comercial"
let mermaid = informe["mermaid"] as! String
var papel = CGRect(x:0,y:0,width:595,height:842)
let tinta = NSColor(calibratedRed:0.11,green:0.17,blue:0.21,alpha:1)
let verde = NSColor(calibratedRed:0.02,green:0.34,blue:0.30,alpha:1)
let claro = NSColor(calibratedRed:0.92,green:0.96,blue:0.95,alpha:1)
let gris = NSColor(calibratedWhite:0.34,alpha:1)
let linea = NSColor(calibratedWhite:0.82,alpha:1)
let margen: CGFloat = 40
func obj(_ o:Objeto,_ k:String)->Objeto { o[k] as! Objeto }
func s(_ o:Objeto,_ k:String)->String { o[k] as! String }
func json(_ o:Any)->String { String(decoding:try! JSONSerialization.data(withJSONObject:o, options:[.sortedKeys,.withoutEscapingSlashes]),as:UTF8.self) }
func caja(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat)->CGRect { CGRect(x:x,y:842-y-h,width:w,height:h) }

final class Documento {
    let ruta:URL, temp:URL, pdf:CGContext
    init(_ nombre:String) {
        ruta=URL(fileURLWithPath:"rfc-prd/"+nombre)
        temp=ruta.deletingLastPathComponent().appendingPathComponent(UUID().uuidString+".tmp")
        pdf=CGContext(temp as CFURL,mediaBox:&papel,[kCGPDFContextAuthor:"Rodrigo Novas",kCGPDFContextTitle:"Agente supervisado de onboarding"] as CFDictionary)!
    }
    func guardar() throws {
        pdf.closePDF()
        if FileManager.default.fileExists(atPath:ruta.path) { _=try FileManager.default.replaceItemAt(ruta,withItemAt:temp) }
        else { try FileManager.default.moveItem(at:temp,to:ruta) }
        print(ruta.path)
    }
    func rect(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat,_ color:NSColor) {
        pdf.setFillColor(color.cgColor); pdf.fill(caja(x,y,w,h))
    }
    @discardableResult func txt(_ str:String,_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ size:CGFloat=11,_ weight:NSFont.Weight = .regular,_ color:NSColor=tinta,mono:Bool=false)->CGFloat {
        let estilo=NSMutableParagraphStyle(); estilo.lineSpacing=2
        let font=mono ? NSFont.monospacedSystemFont(ofSize:size,weight:weight) : NSFont.systemFont(ofSize:size,weight:weight)
        let cadena=NSAttributedString(string:str,attributes:[.font:font,.foregroundColor:color,.paragraphStyle:estilo])
        let opt:NSString.DrawingOptions=[.usesLineFragmentOrigin,.usesFontLeading]
        let h=ceil(cadena.boundingRect(with:CGSize(width:w,height:1600),options:opt).height)+2
        cadena.draw(with:caja(x,y,w,h),options:opt)
        return y+h
    }
    func titulo(_ str:String,_ y:CGFloat)->CGFloat { txt(str,40,y,515,15.5,.semibold,verde)+5 }
    func parrafo(_ str:String,_ y:CGFloat)->CGFloat { txt(str,40,y,515,11)+8 }
    func pagina(_ titulo:String,_ bajada:String,_ pagina:Int,_ total:Int) {
        pdf.beginPDFPage(nil); NSGraphicsContext.current=NSGraphicsContext(cgContext:pdf,flipped:false)
        let destino=pagina==1 ? repo : "RODRIGO NOVAS   /   ONBOARDING COMERCIAL"
        txt(destino,40,25,515,10,.medium,verde)
        if pagina==1 { pdf.setURL(URL(string:repo)! as CFURL,for:caja(40,25,370,16)) }
        txt(titulo,40,49,515,25,.bold)
        txt(bajada,40,87,515,11,.regular,gris)
        rect(40,798,515,0.6,linea)
        txt("FDE   /   Preentrega 4     ·     Rodrigo Novas",40,807,430,9,.regular,gris)
        txt("\(pagina) / \(total)",520,807,40,9,.regular,gris)
    }
    func cerrar(_ y:CGFloat) { precondition(y<790,"Contenido fuera de página: \(y)"); pdf.endPDFPage() }
    func flecha(_ puntos:[(CGFloat,CGFloat)]) {
        let ps=puntos.map { CGPoint(x:$0.0,y:842-$0.1) }
        pdf.setStrokeColor(verde.cgColor);pdf.setLineWidth(1.3);pdf.beginPath()
        pdf.move(to:ps.first!);for q in ps.dropFirst(){pdf.addLine(to:q)};pdf.strokePath()
        let p=ps[ps.count-2], q=ps.last!, a=atan2(q.y-p.y,q.x-p.x)
        pdf.setFillColor(verde.cgColor);pdf.beginPath();pdf.move(to:q)
        for d in [-0.5,0.5] {pdf.addLine(to:CGPoint(x:q.x-7*cos(a+d),y:q.y-7*sin(a+d)))}
        pdf.closePath();pdf.fillPath()
    }
    func nodo(_ nombre:String,_ x:CGFloat,_ y:CGFloat,_ w:CGFloat) {
        rect(x,y,w,26,claro);txt(nombre,x+7,y+5,w-11,10,.semibold,verde)
    }
}
let d=Documento("FDE_PE4_Novas_Rodrigo.pdf")
d.pagina("Agente supervisado de onboarding","Arquitectura, herramientas y controles de escritura",1,3)
var y=d.parrafo("Implementé un agente que consulta documentación con permisos, lee oportunidades y propone cambios en un CRM ficticio. Sales revisa la oportunidad, el texto y su versión antes de autorizar una escritura.",121)
y=d.titulo("Grafo de LangGraph",y+1)
let t=y
d.nodo("Inicio",40,t+20,55);d.nodo("decidir",150,t+20,82)
d.nodo("ejecutar_herramienta",360,t+20,151);d.nodo("pedir_aprobacion",150,t+90,119)
d.nodo("responder",360,t+90,85);d.nodo("Fin",503,t+90,49)
d.flecha([(95,t+33),(150,t+33)])
d.flecha([(232,t+27),(360,t+27)])
d.flecha([(425,t+20),(425,t+5),(195,t+5),(195,t+20)])
d.flecha([(175,t+46),(175,t+90)])
d.flecha([(232,t+40),(286,t+40),(286,t+84),(378,t+84),(378,t+90)])
d.flecha([(269,t+96),(315,t+96),(315,t+52),(400,t+52),(400,t+46)])
d.flecha([(269,t+109),(360,t+109)])
d.flecha([(445,t+103),(503,t+103)])
d.txt("aprueba",317,t+56,58,8,.regular,gris)
d.txt("rechaza",285,t+111,63,8,.regular,gris)
y=t+137
let edges=mermaid.split(separator:"\n").map{$0.trimmingCharacters(in:.whitespaces)}.filter{$0.contains("-->") || $0.contains("-.->")}
d.txt("Mermaid exportado por draw_mermaid()   ·   docs/agente_pe4.mmd",40,y,515,9.5,.medium,gris)
y+=20
d.rect(40,y,515,68,claro)
for (i,e) in edges.enumerated() {
    let col=i/4
    d.txt(e,48+CGFloat(col)*253,y+6+CGFloat(i%4)*14,249,8.3,.regular,tinta,mono:true)
}
y+=80
y=d.titulo("Cliente MCP por stdio",y)
let mcp=obj(informe,"mcp"), tools=mcp["tools/list"] as! [Objeto], call=obj(mcp,"tools/call")
y=d.txt("$ python src/cliente_mcp.py",40,y,515,10,.medium,tinta,mono:true)+7
for herramienta in tools {
    let schema=obj(herramienta,"inputSchema"), campos=schema["required"] as! [String]
    y=d.txt(s(herramienta,"name")+"("+campos.joined(separator:", ")+")",40,y,515,9.5,.semibold,verde,mono:true)+2
    y=d.txt(s(herramienta,"description"),40,y,515,10)+5
}
y=d.txt("tools/call  "+s(call,"name")+"  "+json(call["arguments"]!),40,y+3,515,9.5,.regular,tinta,mono:true)+3
y=d.txt(json(call["result"]!),40,y,515,9.5,.regular,tinta,mono:true)+9
y=d.parrafo("El cliente negoció la versión 2025-06-18 con un servidor en otro proceso. La consulta leyó SQLite. Solo el supervisor puede registrar una decisión humana; el catálogo MCP expone la lectura y la escritura condicionada a esa decisión.",y)
d.cerrar(y)

d.pagina("Cinco conversaciones verificadas","Trazas del grafo y efectos observados en el CRM simulado",2,3)
y=120
for c in casos {
    let fin=obj(c,"fin"), hilo=s(c,"thread_id")
    let traza=(fin["traza"] as! [String]).map{$0.replacingOccurrences(of:"ejecutar · ",with:"ejecutar ").replacingOccurrences(of:"decidir · ",with:"decidir: ")}.joined(separator:" → ")
    let cabecera=hilo+"   /   "+String(describing:fin["pasos"]!)+" de "+String(describing:fin["max_pasos"]!)+" pasos"
    d.rect(40,y,515,18,claro);d.txt(cabecera,47,y+2,498,9.4,.semibold,verde);y+=21
    y=d.txt("«"+s(c,"consulta")+"»",40,y,515,11,.semibold)+2
    y=d.txt(traza,40,y,515,9.1,.regular,gris)+3
    y=d.txt(s(fin,"respuesta"),40,y,515,10.3)+7
}
y=d.titulo("Reanudación en otro proceso",y+2)
let ini=obj(aprobado,"inicio"), recuperado=obj(aprobado,"recuperado"), fin=obj(aprobado,"fin")
let pausa=obj(ini,"pendiente_aprobacion"), params=obj(pausa,"parametros")
y=d.txt("thread_id = "+s(fin,"thread_id")+"     usuario = "+s(pausa,"usuario"),40,y,515,9.8,.medium,tinta,mono:true)+3
y=d.txt("consultar PID \(ini["pid"]!) → ver PID \(recuperado["pid"]!) → retomar PID \(fin["pid"]!)",40,y,515,9.5,.regular,tinta,mono:true)+4
y=d.txt("interrupt · "+s(pausa,"herramienta")+"  "+json(params),40,y,515,9.2,.regular,tinta,mono:true)+5
y=d.parrafo("El segundo proceso recuperó la misma propuesta desde SqliteSaver. Al aprobar, el tercero aplicó el cambio una vez. Para la propuesta rechazada, el seguimiento y su versión coincidieron antes y después.",y)
d.cerrar(y)

d.pagina("Bitácora y decisiones","Criterios de construcción y revisión",3,3)
y=d.titulo("Tres prompts de la consigna que guiaron el servidor",124)
let consignas=[
    ("Contrato de herramientas","Servidor MCP propio: Al menos 2 herramientas con parámetros tipados, una de lectura y una de escritura."),
    ("Persistencia del cliente","Sistema del cliente simulado: Una base SQLite o un archivo con datos ficticios de tu caso."),
    ("Verificación del protocolo","Servidor MCP probado: Un script cliente lista las herramientas del servidor y llama a una. Las descripciones son lo bastante claras para que el modelo elija bien.")
]
for (n,prompt) in consignas {
    y=d.txt(n,40,y,515,10,.semibold,verde)+2
    y=d.parrafo("«"+prompt+"»",y)
}
y=d.titulo("Error detectado durante la implementación",y+3)
y=d.parrafo("Al probar tools/call con id: null, el servidor ejecutó una lectura y devolvió la oportunidad OP-1043. Corregí la validación del identificador antes de despachar cualquier herramienta. La misma petición ahora devuelve el error JSON-RPC −32600. La prueba test_mcp_rechaza_id_nulo_antes_de_consultar cubre esta regresión.",y)
y=d.titulo("Por qué elegí este diseño",y+3)
y=d.parrafo("El BD puede preguntar qué significa una referencia, consultar una o varias oportunidades o pedir que se guarde un compromiso. Cada pedido necesita evidencias distintas. El nodo decidir usa la intención y las lecturas ya obtenidas para seleccionar el siguiente paso. Las cinco trazas usan intenciones explícitas resueltas localmente; para otras formulaciones, el planificador puede pedir a OpenAI un plan estructurado con el catálogo permitido.",y)
y=d.parrafo("Exigí aprobación para cambiar el seguimiento porque el próximo comercial lo usará como compromiso con el cliente. El servidor vincula la autorización al usuario, la oportunidad, el texto, la versión y el identificador de operación. Si otro operador cambia el registro mientras el hilo está en pausa, la versión impide sobrescribirlo. Si la petición se repite, SQLite devuelve el comprobante previo.",y)
y=d.parrafo("Fijé tres llamadas de herramienta por turno. Un pedido habitual usa una lectura y una escritura; la tercera llamada permite una consulta adicional. Una espera humana no consume pasos. Para comprobar el corte pedí tres oportunidades con un máximo de dos y verifiqué que el agente indicara las dos leídas.",y)
d.cerrar(y)
try d.guardar()

let h=Documento("FDE_Informe_de_implementacion_PE4_Novas_Rodrigo.pdf")
h.pagina("Del diagnóstico a la acción aprobada","Informe de implementación   /   Onboarding comercial",1,1)
y=h.parrafo("Extendí el proyecto para que un comercial pueda consultar documentación, revisar registros y proponer un seguimiento desde una misma conversación. Mantuve las citas y los permisos del RAG de PE3. Para las operaciones sobre el CRM, implementé dos herramientas MCP con datos ficticios en SQLite.",125)
y=h.titulo("Qué ocurrió con las dos propuestas",y+6)
for c in [aprobado,rechazado] {
    let inicio=obj(c,"inicio"), propuesta=obj(obj(inicio,"pendiente_aprobacion"),"parametros")
    let op=s(propuesta,"oportunidad"), antes=obj(obj(c,"antes"),op), despues=obj(obj(c,"despues"),op)
    h.rect(40,y,515,22,claro);h.txt(op+"   /   "+(s(c,"decision")=="aprobar" ? "Aprobada" : "Rechazada"),47,y+3,498,11,.semibold,verde); y+=27
    y=h.parrafo("Propuesta: «"+s(propuesta,"seguimiento")+"». Antes: «"+s(antes,"seguimiento")+"» (v\(antes["version"]!)). Después: «"+s(despues,"seguimiento")+"» (v\(despues["version"]!)).",y)
}
y=h.titulo("Cómo comprobé el comportamiento",y+8)
y=h.parrafo("Ejecuté cinco conversaciones. Una recuperó una definición de la ficha de transferencias y citó el fragmento transferencias:01:01. Otra leyó directamente el próximo seguimiento en el CRM. En las dos propuestas comprobé la pausa, cerré el proceso, recuperé el mismo hilo y apliqué la decisión confirmada. En la quinta conversación, el presupuesto de dos pasos detuvo una solicitud de tres lecturas.",y)
y=h.parrafo("Además, ejecuté un cliente independiente que negoció la sesión MCP, listó ambas herramientas y consultó OP-1043. La bitácora de SQLite registró dos decisiones humanas y una escritura aplicada. El diagrama Mermaid y las pruebas de permisos, repetición y cambios de versión quedaron en el repositorio.",y)
y=h.titulo("Alcance del piloto",y+7)
y=h.parrafo("La demostración operó sobre un CRM ficticio local. Para PE5, el contrato MCP permite sustituir el almacenamiento por el sistema del cliente manteniendo la pausa, los parámetros que revisa la persona y las comprobaciones del grafo.",y)
h.cerrar(y);try h.guardar()
